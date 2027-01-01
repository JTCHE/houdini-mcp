"""Wires between nodes, and nodes that go in on a wire."""

import hou

from . import find, new_nodes, nodes, placement, wire_dots
from . import parameters as parameters_handler


def disconnect_node_input(node_path, input_index=0):
    """Disconnect a specific input on a node."""
    node = find.node(node_path)
    node.setInput(input_index, None)
    return {"disconnected": True, "node": node.path(), "input_index": input_index}


def insert_node(source_path, node_type=None, path=None, reader_path=None, name=None,
                parameters=None, output=0):
    """Put a node on the wires out of `source_path`: a new one of `node_type`,
    or the node at `path`. With `reader_path`, only the wires into that node
    (every input that reads the source, for example the three streams of a
    Vellum chain); else every reader of that output."""
    source = find.node(source_path)
    reader = find.node(reader_path) if reader_path else None
    if path:
        node = find.node(path)
    else:
        if not node_type:
            raise ValueError("insert needs node_type for a new node, or path for one that "
                             "exists.")
        new_nodes.wires_between(source, reader, output)     # no wire, no new node
        made = nodes.create_node(node_type, source.parent().path(), name, position=[0, 0])
        node = hou.node(made["path"])
    node.setUserData(placement.MADE, "1")
    result = new_nodes.insert(node, source, reader, output)
    result["moved"].pop(node.path(), None)
    report = {"path": node.path(), "source": source.path(), "rewired": result["rewired"]}
    report.update(placement.moves_report(result["moved"]))
    if parameters:
        report["parameters"] = parameters_handler.set_parameters(node.path(), parameters)
    return report


def place_chain(paths, reader_path, input_index=0):
    """Wire the nodes at `paths` in order into input `input_index` of
    `reader_path`, and place them as a side chain."""
    chain = [find.item(path) for path in paths]
    reader = find.node(reader_path)
    for node in chain:
        node.setUserData(placement.MADE, "1")
    moved = new_nodes.place_chain(chain, reader, input_index)
    report = {"chain": [node.path() for node in chain], "reader": reader.path(),
              "input": input_index}
    report.update(placement.moves_report(moved))
    return report


def connect_nodes_batch(connections):
    """Connect multiple node pairs at once.

    connections: list of dicts with src_path, dst_path, dst_input_index, src_output_index
    """
    results = []
    for conn in connections:
        # Either end can be a network dot.
        src = find.item(conn["src_path"])
        dst = find.item(conn["dst_path"])
        if isinstance(dst, hou.NetworkDot):
            dst.setInput(src, conn.get("src_output_index", 0))
        else:
            dst.setInput(conn.get("dst_input_index", 0), src, conn.get("src_output_index", 0))
        results.append({
            "src": src.path(), "dst": dst.path(),
            "dst_input": conn.get("dst_input_index", 0),
        })
    report = {"connected": len(results), "connections": results}
    # A node that an agent made was placed before it had this wire, at either
    # end of it. Place it again; a node that the user placed only moves down to
    # make room, as when a new node goes in on a wire. A source that already
    # feeds other nodes keeps its place: its column stands under it.
    readers = {result["dst"] for result in results}
    ends = [hou.node(result["dst"]) for result in results] + [
        node for node in (hou.node(result["src"]) for result in results)
        if node is not None and {reader.path() for reader in node.outputs()} <= readers]
    made = {node.path(): node for node in ends
            if isinstance(node, hou.Node) and node.userData(placement.MADE)}
    if made:
        moved = new_nodes.place(list(made.values()))
        report["placed_again"] = list(made)
        others = {path: move for path, move in moved.items() if path not in made}
        report.update({"moved_" + key: value for key, value in placement.moves_report(others).items()})
    # A new wire that runs down a column past its nodes hangs on dots left of it.
    wire_dots.hang_long_wires([hou.node(result["dst"]) for result in results])
    return report


def reorder_inputs(path, input_indices):
    """Reorder the inputs of a node by specifying the new index order."""
    node = find.node(path)
    # The wired items, not inputs(): a dot on a wire must stay on it.
    current_inputs = [None] * len(node.inputs())
    for connection in node.inputConnections():
        current_inputs[connection.inputIndex()] = connection.inputItem()
    new_inputs = []
    for idx in input_indices:
        if idx is not None and idx < len(current_inputs):
            new_inputs.append(current_inputs[idx])
        else:
            new_inputs.append(None)
    for i, inp in enumerate(new_inputs):
        node.setInput(i, inp)
    return {"path": node.path(), "new_order": input_indices}
