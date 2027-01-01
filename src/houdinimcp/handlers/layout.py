"""The standard layout of a network, as Prettier is for code: the code of the user's Smart
Layout shelf tool, which imports this module and calls `run`.

The graph alone decides the result, so each network has one layout, and a second run
changes nothing. An artist reads it like this:

1. The chain that ends in the main result is one straight line.
2. A node sits below its inputs, in the column of its main input, the first one. A row
   stays free when a wire can pass there without a crossing.
3. A branch stands to the right of the chain that it joins, one row above its reader. It
   stands to the left when fewer wires cross there.
4. A source that is read further down stands further out: the wires nest.
5. A long wire goes straight down in its own lane, on the side where it crosses the fewest
   wires, and a dot turns it into its reader. A
   rounded wire gets no dot under its source, because the editor itself turns it there. It
   gets one only when the curve would pass behind a node.
6. A network box is one block, and no other node comes inside it.
7. Graphs that are not joined stand side by side, the largest first, with a gap.

cells gives the row (rows) and the column (columns, crossings) of each node, lanes the way of
each long wire, spacing the distances, and routing the dots.
"""
from collections import Counter

import hou

from . import drawing, graph, routing, spacing
from . import cells as cell_rules
from . import lanes as lane_rules

# The node types that hold the result of a network.
RESULTS = ("output", "subnetconnector", "suboutput", "usdrender_rop", "usd_rop")
FRAME_MARGIN = 0.25      # between the names and the border of a network box
FRAME_TITLE = 0.7        # room for its title above the nodes


def layout(parent=None, nodes=None, rewire=None):
    """Lay out every node of the network `parent`, or only `nodes`. Most nodes of a
    tidy network stay, or else its top left corner. A sticky note moves with the node
    nearest to it, and a network box fits around its nodes again. With `rewire`, only these nodes can get or lose a dot.
    Returns {"moved": {path: [old, new]}, "rewired": [the nodes that got or lost a
    dot, and cook again]}."""
    nodes = _items(parent) if nodes is None else [
        node for node in nodes if isinstance(node, hou.Node)]
    if not nodes:
        return {"moved": {}, "rewired": []}
    parent = nodes[0].parent()
    if not parent.isEditable():
        raise ValueError(f"{parent.path()} is inside a locked asset: its nodes cannot move.")
    places, wires, lanes = _plan(parent, nodes)
    before = positions(nodes)
    notes = []
    for note in parent.stickyNotes():
        near = min(nodes, key=lambda node: drawing.gap(drawing.box(node), drawing.shape(note)))
        notes.append((note, near, note.position() - near.position()))
    for node, place in places.items():
        node.setPosition(place)
    rewired = routing.route(wires, lanes, rewire)
    moved = moved_since(before)
    if moved:
        _place_notes(parent, notes)
        for frame in parent.networkBoxes():
            if not {item.path() for item in frame.items()}.isdisjoint(moved):
                _fit(frame)
    return {"moved": moved, "rewired": [node.path() for node in rewired]}


def is_standard(network):
    """True when each node is where `layout` puts it. The dots do not count."""
    nodes = _items(network)
    return not nodes or all((node.position() - place).length() < 0.05
                            for node, place in _plan(network, nodes)[0].items())


def _items(network):
    """The nodes of a network, and its own inputs when it is a subnet."""
    nodes = list(network.children())
    try:
        return nodes + list(network.indirectInputs()) if nodes else []
    except hou.InvalidNodeType:
        return nodes


def _plan(network, nodes):
    """({node: position}, the wires between the nodes, their lanes)."""
    # Houdini gives a new object each time for an input of a subnet: find it by path.
    by_path = {node.path(): node for node in nodes}
    wires = [(by_path[source.path()], *rest) for source, *rest in graph.wires(
        [node for node in nodes if isinstance(node, hou.Node)]) if source.path() in by_path
        and all(reader.path() in by_path for dot in rest[-1] for reader in graph.readers(dot))]
    cells = cell_rules.cells(
        nodes, [wire[:4] for wire in wires],
        lambda item: item.parentNetworkBox(),
        [node for node in nodes if isinstance(node, hou.Node)
         and node.type().name().split("::")[0] in RESULTS], drawing.vertical(network))
    lanes = lane_rules.lanes(cells, [wire[:4] for wire in wires], drawing.vertical(network))
    frames = [[by_path[item.path()] for item in frame.items() if item.path() in by_path]
              for frame in network.networkBoxes()]
    places = spacing.positions(cells, lanes, [frame for frame in frames if frame],
                               drawing.vertical(network))
    offset = _offset(places)
    return {node: hou.Vector2(*place) + offset for node, place in places.items()}, wires, lanes


def _offset(places):
    """From the places to the network: most nodes stay where they are, so a new branch on
    the left does not push the rest. In a messy network the top left corner stays."""
    offsets = Counter(tuple(round(value, 1) for value in node.position() - hou.Vector2(*place))
                      for node, place in places.items())
    common, count = offsets.most_common(1)[0]
    if count * 2 < len(places):
        return _corner(node.position() for node in places) - _corner(places.values())
    return next(node.position() - hou.Vector2(*place) for node, place in places.items()
                if tuple(round(value, 1) for value in node.position() - hou.Vector2(*place))
                == common)


def _fit(frame):
    """Fit a box around its nodes and their names, with room for its title."""
    frame.fitAroundContents()
    left, bottom, right, top = drawing.shape(frame)
    names = [drawing.box(item)[2] + FRAME_MARGIN for item in frame.items()
             if isinstance(item, hou.Node)]
    title = left + len(frame.comment()) * drawing.CHARACTER + FRAME_MARGIN
    frame.setBounds(hou.BoundingRect(left, bottom, max([right, title] + names),
                                     top + (FRAME_TITLE if frame.comment() else 0.0)))


def _corner(places):
    """The top left corner of some positions."""
    places = list(places)
    return hou.Vector2(min(place[0] for place in places), max(place[1] for place in places))


def run():
    """Shelf tool: lay out the selected nodes of the network under the cursor, or the
    whole network when nothing is selected."""
    editor = hou.ui.paneTabUnderCursor()
    if not isinstance(editor, hou.NetworkEditor):
        editor = hou.ui.paneTabOfType(hou.paneTabType.NetworkEditor)
    network = editor.pwd()
    selected = [node for node in hou.selectedNodes() if node.parent() == network]
    with hou.undos.group("Smart Layout"):
        layout(network, selected or None)


def positions(nodes):
    return {node: node.position() for node in nodes}


def moved_since(before):
    """{path: [old, new]} of the nodes in `before` (see positions) that moved."""
    return {node.path(): [list(old), list(node.position())] for node, old in before.items()
            if (old - node.position()).length() > 1e-4}


def _place_notes(network, notes):
    """Put each sticky note where it was next to its node, or else in the
    first free place right of, left of, above or under that node."""
    taken = [drawing.box(node) for node in network.children()]
    for note, near, offset in notes:
        width, height = drawing.size(note)
        left, bottom, right, top = drawing.box(near)
        far_right = max(one[2] for one in taken)
        for spot in (near.position() + offset,
                     hou.Vector2(right + 0.3, top - height),
                     hou.Vector2(left - width - 0.3, top - height),
                     hou.Vector2(left, top + 0.3),
                     hou.Vector2(left, bottom - height - 0.3),
                     hou.Vector2(far_right + 0.5, top - height)):
            note.setPosition(spot)
            if not any(drawing.overlap(drawing.shape(note), one, 0.1) for one in taken):
                break
        taken.append(drawing.shape(note))
