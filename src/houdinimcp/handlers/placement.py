"""Where a node goes on the canvas: the layout code, by node path."""

from . import faults, find, layout, new_nodes


def layout_problems(path):
    """The layout faults of a network: a node above its input, and two nodes
    in one slot, where one name covers the other. A position alone does not
    show that; this is what a picture of the network editor would show."""
    network = find.node(path)
    found = faults.problems(network)
    return {"path": path, "nodes": len(network.children()), "count": len(found),
            "problems": found}


def layout_children(node_path="/obj", paths=None):
    """Tidy the nodes of a network.

    `paths` names the nodes to move. Without it every node in the network
    moves, and the positions that a person set by hand are lost: only do that
    when the user asked for it.
    """
    node = find.node(node_path)
    if paths:
        items = [find.item(path) for path in paths]
        node = items[0].parent()
        moved = layout.layout(nodes=items)
        report = {"path": node.path(), "laid_out": len(items)}
    else:
        moved = layout.layout(node)
        report = {"path": node.path(), "laid_out": "every node in this network",
                  "warning": "Every node moved, and that includes the nodes that the user "
                             "placed by hand. Give `paths` to move only your own nodes."}
    report.update(moves_report(moved))
    return report


def moves_report(moved, limit=40):
    """{path: [old, new]} as a short report: every move, up to `limit`."""
    rounded = {path: [[round(v, 2) for v in old], [round(v, 2) for v in new]]
               for path, (old, new) in moved.items()}
    if len(rounded) <= limit:
        return {"moved": rounded} if rounded else {}
    return {"moved_count": len(rounded), "moved": dict(list(rounded.items())[:limit])}

MADE = "houdinimcp_made"


def place_nodes(nodes):
    """Put new nodes where an artist would: next to their inputs, in a free slot.

    Houdini's own layout moves every node in the network. A new node that
    places itself removes the reason to call that. Only the readers of the
    node move, and only down, to make room; a node they then cover moves down
    too. Each node is marked as made by an agent, so a later wire can place it
    again without a move of a node that the user placed. Returns the moves of
    the other nodes. The tool dispatch adds the layout faults (layout_watch).
    """
    for node in nodes:
        node.setUserData(MADE, "1")
    moved = new_nodes.place(nodes)
    for node in nodes:
        moved.pop(node.path(), None)
    return moves_report(moved)
