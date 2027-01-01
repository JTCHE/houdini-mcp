"""The layout of a whole network: the code of the user's Smart Layout shelf
tool, which imports this module and calls `run`.

The built-in "Layout Selected Nodes" packs nodes by a spring model, which moves
work that was already arranged and makes long diagonal wires. This module puts
the nodes on a grid instead: one row per dependency depth, and each node in
the column of its first input. Other inputs go to the right.
"""
import hou

from . import drawing, graph, wire_dots
from .drawing import COLUMN_STEP, ROW_STEP


def layout(parent=None, nodes=None):
    """Lay out every node of the network `parent`, or only `nodes`. Their
    top-left corner stays. A sticky note moves with the node nearest to it, and
    a network box fits around its nodes again. Returns {path: [old, new]} of
    the nodes that moved."""
    nodes = [node for node in (parent.children() if nodes is None else nodes)
             if isinstance(node, hou.Node)]
    if not nodes:
        return {}
    parent = nodes[0].parent()
    if not parent.isEditable():
        raise ValueError(f"{parent.path()} is inside a locked asset: its nodes cannot move.")
    before = positions(nodes)
    left = min(place[0] for place in before.values())
    top = max(place[1] for place in before.values())
    notes = []
    for note in parent.stickyNotes():
        near = min(nodes, key=lambda node: drawing.gap(drawing.box(node), drawing.shape(note)))
        notes.append((note, near, note.position() - near.position()))

    depth = graph.depths(nodes)
    column = _columns(nodes, depth)
    # A VOP or COP network reads from left to right: the same grid, turned.
    across = max(drawing.size(node)[1] for node in nodes) + 0.5
    for node in nodes:
        if drawing.vertical(parent):
            offset = hou.Vector2(column[node] * COLUMN_STEP, -depth[node] * ROW_STEP)
        else:
            offset = hou.Vector2(depth[node] * COLUMN_STEP, -column[node] * across)
        node.setPosition(hou.Vector2(left, top) + offset)

    moved = moved_since(before)
    wire_dots.hang_long_wires(nodes)
    _place_notes(parent, notes)
    for frame in parent.networkBoxes():
        if any(item.path() in moved for item in frame.items() if isinstance(item, hou.Node)):
            frame.fitAroundContents()
    return moved


def run():
    """Shelf tool: lay out the selected nodes of the network under the cursor."""
    editor = hou.ui.paneTabUnderCursor()
    if not isinstance(editor, hou.NetworkEditor):
        editor = hou.ui.paneTabOfType(hou.paneTabType.NetworkEditor)
    network = editor.pwd()
    selected = [node for node in hou.selectedNodes() if node.parent() == network]
    if not selected:
        hou.ui.setStatusMessage("Smart Layout: select the nodes to lay out.",
                                hou.severityType.Warning)
        return
    with hou.undos.group("Smart Layout"):
        layout(nodes=selected)


def positions(nodes):
    return {node: node.position() for node in nodes}


def moved_since(before):
    """{path: [old, new]} of the nodes in `before` (see positions) that moved."""
    return {node.path(): [list(old), list(node.position())] for node, old in before.items()
            if (old - node.position()).length() > 1e-4}


def _columns(nodes, depth):
    """Column of each node.

    A node sits in the column of its first input, so a chain reads straight
    down the page. The other inputs of a node start a new chain in the first
    free column to its right. Chains are walked up from the end nodes, the
    leftmost end node first, so that its chain is the trunk in column 0.
    """
    inside = set(nodes)
    column = {}
    used = {}      # column -> rows covered by the chains already put there

    def put(node, start):
        chain = [node]
        while chain[-1].inputs():
            parent = chain[-1].inputs()[0]
            if parent not in inside or parent in column or parent in chain:
                break
            chain.append(parent)
        top = min(depth[one] for one in chain)
        bottom = max(depth[one] for one in chain)
        # Keep one empty row to the next chain in the column, else the two
        # chains read as one.
        padded = set(range(top - 1, bottom + 2))
        free = start
        while used.get(free, set()) & padded:
            free += 1
        used.setdefault(free, set()).update(range(top, bottom + 1))
        for one in chain:
            column[one] = free
        for one in chain:
            for side in one.inputs()[1:]:
                if side in inside and side not in column:
                    put(side, free + 1)

    def left_first(node):
        return (node.position()[0], -node.position()[1], node.name())

    ends = [node for node in nodes if not inside & set(node.outputs())]
    for node in sorted(ends, key=left_first) + sorted(nodes, key=left_first):
        if node not in column:      # the second list catches feedback loops
            put(node, 0)
    return column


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
