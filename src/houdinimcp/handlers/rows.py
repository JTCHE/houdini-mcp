"""The row of each block of a graph: the rows that make the wires shortest.

This is the network simplex method (Gansner and others, 1993, the ranking of
Graphviz dot). A wire goes down by at least the height of its source, and the sum of
all wire lengths is the smallest. So a source hangs just above its first
reader, and a side chain ends just above the node that it feeds.
"""
# A wire near the top weighs a little more, so spare length goes to the bottom.
WEIGHT = 1 << 20


def rows(blocks, wires, heights, loose=frozenset()):
    """{block: row} for one connected graph without loops. `wires` is a list of
    (source, reader), and those in `loose` leave one more row free."""
    lengths = {wire: heights[wire[0]] + (wire in loose) for wire in wires}
    first = _earliest(blocks, lengths)
    weights = {}
    for source, reader in wires:
        weights[source, reader] = weights.get((source, reader), 0) + WEIGHT - first[source]
    row = dict(first)
    parent = _tight_tree(blocks, weights, lengths, row)
    while _improve(blocks, weights, lengths, row, parent):
        pass
    top = min(row.values())
    return {block: row[block] - top for block in blocks}


def _earliest(blocks, lengths):
    """The longest path from a source to each block."""
    inputs = {block: [] for block in blocks}
    for source, reader in lengths:
        inputs[reader].append(source)
    row = {}
    for start in blocks:
        todo = [start]
        while todo:
            missing = [source for source in inputs[todo[-1]] if source not in row]
            if missing:
                todo.append(missing[0])
                continue
            block = todo.pop()
            row[block] = max((row[one] + lengths[one, block] for one in inputs[block]), default=0)
    return row


def _slack(wire, lengths, row):
    return row[wire[1]] - row[wire[0]] - lengths[wire]


def _tight_tree(blocks, weights, lengths, row):
    """{block: the wire that joins it to the tree} over wires with no slack. It
    moves the part that is done until a next wire fits."""
    parent = {blocks[0]: None}
    while len(parent) < len(blocks):
        crossing = [wire for wire in weights if (wire[0] in parent) != (wire[1] in parent)]
        wire = min(crossing, key=lambda one: _slack(one, lengths, row))
        slack = _slack(wire, lengths, row)
        source_inside = wire[0] in parent
        for block in parent:
            row[block] += slack if source_inside else -slack
        parent[wire[1] if source_inside else wire[0]] = wire
    return parent


def _improve(blocks, weights, lengths, row, parent):
    """Exchange one wire of the tree for a better one. False at the optimum."""
    branches = {block: [] for block in blocks}
    for block, wire in parent.items():
        if wire is not None:
            branches[wire[0] if wire[1] == block else wire[1]].append(block)
    order = [next(block for block, wire in parent.items() if wire is None)]
    for block in order:
        order.extend(branches[block])
    # How much weight leaves each subtree, less the weight that enters it.
    leaves = dict.fromkeys(blocks, 0)
    for (source, reader), weight in weights.items():
        leaves[source] += weight
        leaves[reader] -= weight
    for block in reversed(order[1:]):
        wire = parent[block]
        leaves[wire[0] if wire[1] == block else wire[1]] += leaves[block]
    for block in order[1:]:
        # The subtree can only move away from the wire that holds it.
        down = parent[block][1] == block
        if leaves[block] > 0 if down else leaves[block] < 0:
            break
    else:
        return False
    subtree = [block]
    for one in subtree:
        subtree.extend(branches[one])
    inside = set(subtree)
    crossing = [wire for wire in weights if (wire[0] in inside) != (wire[1] in inside)
                and (wire[0] in inside) == down]
    wire = min(crossing, key=lambda one: _slack(one, lengths, row))
    slack = _slack(wire, lengths, row)
    for one in inside:
        row[one] += slack if down else -slack
    # Hang the subtree on the new wire: turn round the path from there to its root.
    one, held = (wire[0] if wire[0] in inside else wire[1]), wire
    while True:
        above, parent[one] = parent[one], held
        if one == block:
            return True
        one, held = (above[0] if above[1] == one else above[1]), above
