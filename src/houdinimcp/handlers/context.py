"""Scene context and introspection handlers."""
import hou

from . import match


def wire_source(connection):
    """What feeds one input, by name inside the network.

    `hou.Node.inputs()` gives the node at the far end and hides a dot on the
    way. A script that reads it and deletes "the input" deletes the wrong node.
    So the item that is directly wired comes first, and the far node after it.
    """
    item = connection.inputItem()
    far = connection.inputNode()
    if isinstance(item, hou.NetworkDot):
        return {"dot": item.name(), "from": far.name() if far else None}
    if isinstance(item, hou.SubnetIndirectInput):
        return {"subnet_input": item.number(), "from": far.path() if far else None}
    return {"from": far.name() if far else None}


def _wire_text(name, connection):
    source = wire_source(connection)
    via = f" via {source['dot']}" if "dot" in source else (
        f" via subnet input {source['subnet_input']}" if "subnet_input" in source else "")
    return f"{source['from']}{via} -> {name}[{connection.inputIndex()}]"


def get_network_overview(path="/obj", pattern=None, node_type=None, compact=False):
    """The nodes of one network and the wires between them, by name.

    Names are relative to the network: the parent path once, not on every
    line. `pattern` and `node_type` keep some nodes, and a wire is kept when
    either end is kept. `compact` returns only the wires.
    """
    network = hou.node(path)
    if not network:
        raise ValueError(f"Node not found: {path}")
    kept = [child for child in network.children()
            if match.matches(pattern, child.name())
            and (not node_type or match.matches(node_type, child.type().name()))]
    names = {child.name() for child in kept}
    wires, nodes = [], []
    for child in network.children():
        for connection in child.inputConnections():
            source = connection.inputNode()
            if child.name() in names or (source is not None and source.name() in names):
                wires.append(_wire_text(child.name(), connection))
    if compact:
        return {"path": path, "node_count": len(kept), "wires": wires}
    for child in kept:
        info = {"name": child.name(), "type": child.type().name()}
        inputs = [{"index": connection.inputIndex(), **wire_source(connection)}
                  for connection in child.inputConnections()]
        if inputs:
            info["inputs"] = inputs
        # outputs() follows dots; outputConnections() stops at a dot.
        readers = sorted({reader.name() for reader in child.outputs()})
        if readers:
            info["outputs"] = readers
        set_flags = flags(child)
        if set_flags:
            info["flags"] = set_flags
        nodes.append(info)
    dots = [{"dot": dot.name(), "from": dot.inputItem().name() if dot.inputItem() else None,
             "readers": len(dot.outputConnections())} for dot in network.networkDots()]
    report = {"path": path, "node_count": len(nodes), "nodes": nodes}
    if dots:
        report["dots"] = dots
    return report


def flags(node):
    """The display, render and bypass flags that are set on a node."""
    return [flag for flag, ask in (("display", "isDisplayFlagSet"),
                                   ("render", "isRenderFlagSet"),
                                   ("bypass", "isBypassed"))
            if getattr(node, ask, lambda: False)()]


def upstream(path, depth=None):
    """The nodes that `path` cooks from, nearest first, to `depth` steps.

    A node comes once, at its shortest distance, however many branches read
    it. A node can come through a wire or through a parameter that names it
    (an Object Merge, a DOP source). A cache node also gives what it reads:
    Load From Disk, the version, the file at this frame and whether it exists.
    """
    from . import cache

    root = hou.node(path)
    if not root:
        raise ValueError(f"Node not found: {path}")
    most = 20 if depth is None else int(depth)
    distance = {root.path(): 0}
    queue = [root]
    rows, cut = [], []
    for node in queue:
        inputs = [one for one in node.inputs() if one]
        references = [one for one in node.references(include_children=False)
                      if one not in inputs and one != node]
        row = {"path": node.path(), "type": node.type().name(),
               "depth": distance[node.path()], "flags": flags(node)}
        if inputs:
            row["inputs"] = [one.path() for one in inputs]
        if references:
            row["references"] = [one.path() for one in references]
        if cache.is_cache(node):
            row["cache"] = {key: value for key, value in cache.describe_cache(node).items()
                            if key not in ("path", "type", "unexpanded")}
        rows.append(row)
        if distance[node.path()] == most:
            if inputs or references:
                cut.append(node.path())
            continue
        for one in inputs + references:
            if one.path() not in distance:
                distance[one.path()] = distance[node.path()] + 1
                queue.append(one)
    report = {"path": path, "count": len(rows), "nodes": rows}
    if cut:
        report["not_walked"] = (f"{len(cut)} nodes at depth {most} have inputs that were "
                                f"not read: {', '.join(cut[:10])}. Raise depth, or call "
                                f"upstream on one of them.")
    return report


def explain_node(path):
    """Get a human-readable explanation of a node: type, parms, connections."""
    node = hou.node(path)
    if not node:
        raise ValueError(f"Node not found: {path}")
    node_type = node.type()
    parms = []
    for parm in node.parms():
        if parm.isAtDefault():
            continue
        parms.append({
            "name": parm.name(),
            "label": parm.parmTemplate().label(),
            "value": str(parm.eval()),
        })
    inputs = []
    for connection in node.inputConnections():
        inputs.append({"index": connection.inputIndex(), **wire_source(connection)})
    outputs = [{"path": out.path(), "type": out.type().name()} for out in node.outputs()]
    return {
        "path": node.path(),
        "type": node_type.name(),
        "label": node_type.description(),
        "category": node_type.category().name(),
        "non_default_parms": parms,
        "inputs": inputs,
        "outputs": outputs,
        "comment": node.comment(),
    }


def get_scene_summary():
    """Get a high-level summary of the entire scene."""
    root = hou.node("/")
    all_nodes = root.allSubChildren()
    type_counts = {}
    for n in all_nodes:
        cat = n.type().category().name()
        type_counts[cat] = type_counts.get(cat, 0) + 1
    hip_file = hou.hipFile.name()
    return {
        "file": hip_file,
        "total_nodes": len(all_nodes),
        "category_counts": type_counts,
        "fps": hou.fps(),
        "frame_range": list(hou.playbar.frameRange()),
        "current_frame": hou.intFrame(),
    }


def get_selection():
    """Get the currently selected nodes."""
    selected = hou.selectedNodes()
    nodes = []
    for n in selected:
        nodes.append({
            "name": n.name(),
            "path": n.path(),
            "type": n.type().name(),
        })
    return {"count": len(nodes), "nodes": nodes}


def set_selection(paths):
    """Set the node selection to the given list of paths."""
    nodes = []
    for p in paths:
        n = hou.node(p)
        if not n:
            raise ValueError(f"Node not found: {p}")
        nodes.append(n)
    # Clear current selection
    for n in hou.selectedNodes():
        n.setSelected(False)
    for n in nodes:
        n.setSelected(True)
    return {"selected": [n.path() for n in nodes]}
