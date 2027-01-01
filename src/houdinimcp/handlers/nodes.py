"""Node CRUD, wiring, flags, layout, and material handlers."""
import difflib

import hou

from . import drawing, find, placement
from . import parameters as parameters_handler
from ..rules import house


def create_node(node_type, parent_path="/obj", name=None, position=None, parameters=None,
                input_path=None):
    """Make a node in any kind of network, wire its first input, place it, and
    write its parameters."""
    parent = find.node(parent_path)
    source = find.node(input_path) if input_path else None
    node, helpers = _make(parent, node_type, name)
    report = {"path": node.path(), "type": node.type().name()}
    rule = house_rule(node)
    if rule:
        report["house_rule"] = rule
    if name and node.name() != name:
        report["renamed_by_houdini"] = (f"The name '{name}' was in use. Use the path in this "
                                        f"result from now on.")
    if source:
        node.setInput(0, source)
        report["input"] = source.path()
    if position and len(position) >= 2:
        node.setPosition([position[0], position[1]])
        placement.place_nodes(helpers)
    else:
        report.update(placement.place_nodes([node] + helpers))
    if helpers:
        report["also_made"] = [helper.name() for helper in helpers]
    if parameters:
        # The same write path as parm_set, so a write that does nothing is
        # reported here too instead of passing for success.
        written = parameters_handler.set_parameters(node.path(), parameters)
        # A clean write needs no report: the caller sent the value. Only a
        # write that failed or that carries a warning comes back.
        report["parameters_set"] = written["applied_count"]
        if written["changes"]:
            report["parameters"] = written["changes"]
        if written["not_applied"]:
            report["not_applied"] = written["not_applied"]
    return report


def _make(parent, node_type, name):
    """(the new node, the nodes that its creation script made next to it)."""
    there = set(parent.children())
    try:
        node = parent.createNode(node_type, node_name=name)
    except hou.Error as error:
        # Houdini can raise after it made the node: an asset with a node inside
        # that this kind of network does not take.
        for child in parent.children():
            if child not in there:
                child.destroy()
        raise ValueError(_refusal(parent, node_type, error)) from error
    return node, [child for child in parent.children() if child not in there and child != node]


def _refusal(parent, node_type, error):
    """Why `parent` did not take a node of `node_type`."""
    if node_type in parent.childTypeCategory().nodeTypes():
        return (f"{parent.path()} does not take a '{node_type}' node, so nothing was made. The "
                f"type is for another kind of network of the same category. Houdini said: "
                f"{error}")
    close = close_types(parent, node_type)
    hint = (f"Did you mean: {', '.join(close)}?" if close else
            "Read the type names with scene_overview mode 'node_types'.")
    return f"Houdini has no node type '{node_type}' in {parent.path()}. {hint}"


def house_rule(node):
    """The convention of the user that a new node breaks, or None."""
    if not house.on("clean-networks"):
        return None
    kind = node.type().name()
    if kind in ("attribexpression", "groupexpression"):
        return ("An Expression SOP hides its logic behind a preset menu and fields. Use an "
                "Attribute Wrangle with the same one line instead, for example "
                "`@P = lerp(v@center, @P, 1.4);` or `i@group_name = condition;`.")
    if kind == "output":
        others = [other.path() for other in node.parent().children()
                  if other != node and other.type().name() == "output"]
        if others:
            return (f"This network already has an Output SOP ({', '.join(others)}). Keep one "
                    f"Output, the last node, named OUT_<NAME>: merge the results into it. "
                    f"A result that another network reads is a Null named OUT_<NAME>.")
    return None


def close_types(parent, node_type, count=5):
    """The node types under `parent` whose names are close to `node_type`.

    A name compares without its namespace and version, so "mountian" finds
    "mountain::2.0" as well as "mountain".
    """
    names = parent.childTypeCategory().nodeTypes()
    bare = {}
    for full in names:
        bare.setdefault(hou.hda.componentsFromFullNodeTypeName(full)[2], []).append(full)
    found = difflib.get_close_matches(node_type, list(bare), n=count, cutoff=0.7)
    return [full for name in found for full in bare[name]][:count]


def delete_nodes(paths, force=False):
    """Delete nodes, dots, sticky notes or network boxes.

    A node that feeds a node outside `paths` is refused unless `force`: a
    script that took a node behind a dot for "the input" deletes a node that
    the graph still reads, and the cook goes empty with no error.
    """
    items = []
    for path in paths:
        items.append(find.item(path))
    going = {item.path() for item in items}
    if not force:
        kept = {}
        for item in items:
            if not isinstance(item, hou.Node):
                continue
            # outputs() follows dots; outputConnections() stops at a dot.
            readers = sorted({reader.path() for reader in item.outputs()} - going)
            if readers:
                kept[item.path()] = readers
        if kept:
            raise ValueError(
                f"Nothing deleted. These nodes still feed nodes that stay: {kept}. Rewire "
                f"the readers first, add them to paths, or give force=true.")
    deleted = []
    for item in items:
        deleted.append(item.path())
        item.destroy()
    return {"deleted": deleted}


def set_node_flags(node_path, display=None, render=None, bypass=None):
    """Set display, render, and/or bypass flags on a node."""
    node = find.node(node_path)
    changes = []
    if display is not None:
        node.setDisplayFlag(display)
        changes.append(f"display={display}")
    if render is not None:
        node.setRenderFlag(render)
        changes.append(f"render={render}")
    if bypass is not None:
        node.bypass(bypass)
        changes.append(f"bypass={bypass}")
    return {"path": node.path(), "changes": changes}


def set_node_color(node_path, color):
    """Set a node's color as [r, g, b] (0-1 range)."""
    node = find.node(node_path)
    if len(color) != 3:
        raise ValueError(f"Color must be [r, g, b], got: {color}")
    node.setColor(hou.Color(color[0], color[1], color[2]))
    return {"path": node.path(), "color": color}

COPY_OF = "houdinimcp_copy_of"


def copy_nodes(paths, destination_path=None, suffix=None, names=None):
    """Copy a set of nodes, and say which copy came from which node.

    `hou.copyNodesTo` returns the copies in an order of its own, so a loop
    that pairs the sources with the copies by position names them wrong. Each
    source carries its path in its user data during the copy, and the copy
    that carries the same data is its copy. The wires inside the set stay; a
    wire from a node outside the set goes to the same node. Copies in the same
    network go to the right of the sources.
    """
    sources = [find.node(path) for path in paths]
    network = find.node(destination_path) if destination_path else sources[0].parent()
    for node in sources:
        node.setUserData(COPY_OF, node.path())
    try:
        copies = {copy.userData(COPY_OF): copy for copy in hou.copyNodesTo(sources, network)}
    finally:
        for node in sources:
            node.destroyUserData(COPY_OF, must_exist=False)
    for copy in copies.values():
        copy.destroyUserData(COPY_OF, must_exist=False)
        copy.setUserData(placement.MADE, "1")

    inside = {node.path() for node in sources}
    unwired, renamed = [], []
    for node in sources:
        copy = copies[node.path()]
        # A wire from outside the set: the copy reads the same node.
        for wire in node.inputConnections():
            source, index = wire.inputNode(), wire.inputIndex()
            if source is None or source.path() in inside or copy.input(index) is not None:
                continue
            if source.parent() == network:
                copy.setInput(index, source, wire.outputIndex())
            else:
                unwired.append({"copy": copy, "input": index, "was": source.path()})
        wanted = (names or {}).get(node.path()) or (names or {}).get(node.name()) \
            or (node.name() + suffix if suffix else None)
        if wanted:
            copy.setName(wanted, unique_name=True)
            if copy.name() != wanted:
                renamed.append({"asked": wanted, "got": copy.name()})

    if network == sources[0].parent():
        xs = [node.position()[0] for node in sources]
        shift = hou.Vector2(max(xs) - min(xs) + drawing.COLUMN_STEP, 0.0)
        for node in sources:
            copies[node.path()].setPosition(node.position() + shift)
    report = {"copies": {path: copy.path() for path, copy in copies.items()},
              "network": network.path()}
    if renamed:
        report["renamed_by_houdini"] = renamed
    if unwired:
        # The path after the rename, so it is the path that exists.
        report["not_wired"] = [{**entry, "copy": entry["copy"].path()} for entry in unwired]
        report["note"] = ("These inputs came from nodes in another network, so the copies "
                          "have no input there. Wire them with connect.")
    return report


def move_node(path, destination_path):
    """Move a node to a new parent."""
    node = find.node(path)
    dest = find.node(destination_path)
    items = hou.moveNodesTo([node], dest)
    new_node = items[0]
    return {"path": new_node.path(), "name": new_node.name(), "type": new_node.type().name()}


def rename_node(path, new_name):
    """Rename a node."""
    node = find.node(path)
    old_name = node.name()
    node.setName(new_name)
    return {"old_name": old_name, "new_name": node.name(), "path": node.path()}


def move_on_canvas(path, position):
    """Put a node at [x, y] in its network."""
    node = find.node(path)
    node.setPosition([position[0], position[1]])
    return {"path": node.path(), "position": list(node.position())}
