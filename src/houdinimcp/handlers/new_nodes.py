"""The place of a new node in a network, the way an artist lays one out by hand:

1. A node sits below every one of its inputs. A child is never higher.
2. The first input sets the column: a chain reads straight down the page.
3. A new node on a wire takes the slot under its input. The nodes below it
   move down one row, and they keep their layout.
4. A second branch from the same node goes in the next free column to the
   right, not on top of the first branch.
5. A side branch that merges back ends one row above the node it feeds.
6. A node with no input sits one row above, one column right of its reader.
7. No two nodes share a slot (a slot is wide enough for the node name).
8. New nodes go next to what they connect to, never in a far free area.
"""
import hou

from . import drawing, graph, layout, wire_dots
from .drawing import COLUMN_STEP, ROW_STEP, SLOT_X, SLOT_Y

ACROSS_GAP = 0.2     # free space round a node in a network that reads from left to right


def place(nodes):
    """Place new nodes next to the nodes they connect to. Other nodes only move
    to make room. Returns {path: [old, new]} of every node that moved, the new
    ones included."""
    if not nodes:
        return {}
    network = nodes[0].parent()
    before = layout.positions(network.children())
    depth = graph.depths(nodes)
    if drawing.vertical(network):
        _place_down(network, nodes, depth)
    else:
        _place_across(network, sorted(nodes, key=depth.get))
    return layout.moved_since(before)


def insert(node, source, reader=None, output=0):
    """Put `node` on every wire from output `output` of `source` into `reader`
    (all three streams of a Vellum chain), or into every reader without
    `reader`, then place it: it takes the slot under the source, and the
    readers move down one row with what they feed (rule 3). Returns the moves
    and the rewired inputs."""
    targets = wires_between(source, reader, output)
    node.setInput(0, source, output)
    for target, index in targets:
        target.setInput(index, node)
    return {"moved": place([node]),
            "rewired": [{"reader": target.path(), "input": index} for target, index in targets]}


def wires_between(source, reader=None, output=0):
    """[(reader, input index)] of the wires that `insert` takes."""
    readers = list(dict.fromkeys(source.outputs())) if reader is None else [reader]
    targets = [(target, index) for feeder, port, target, index, _ in graph.wires(readers)
               if feeder == source and port == output]
    if not targets:
        raise ValueError(f"No wire from {source.path()} output {output}"
                         + (f" to {reader.path()}" if reader is not None else "") + ".")
    return targets


def place_chain(chain, reader, index=0):
    """Wire `chain` (in order) into input `index` of `reader` and place it as a
    side chain: the next free column right, the last node one row above the
    reader (rule 5). Returns the moves."""
    for upper, lower in zip(chain, chain[1:]):
        if lower.input(0) != upper:
            lower.setInput(0, upper)
    reader.setInput(index, chain[-1])
    network = reader.parent()
    if not drawing.vertical(network):
        return place(chain)
    before = layout.positions(network.children())
    inside = set(chain)
    # The chain may not rise above its sources outside it (rule 1): when the
    # room above the reader is too small, the reader and its graph move down.
    outside = {feeder for node in chain for feeder in node.inputs()
               if feeder is not None and feeder not in inside}
    if outside:
        room = min(feeder.position()[1] for feeder in outside) - ROW_STEP * (len(chain) + 1)
        _push_down(reader, room, skip=inside | outside)
    others = [node for node in network.children() if node not in inside]
    column, row = reader.position()
    rows = [row + ROW_STEP * (len(chain) - number) for number in range(len(chain))]
    column += COLUMN_STEP
    while any(_occupied(column, one, others) for one in rows):
        column += COLUMN_STEP
    for node, one in zip(chain, rows):
        node.setPosition(hou.Vector2(column, one))
    wire_dots.hang_long_wires(chain + [reader])
    return layout.moved_since(before)


def _place_down(network, nodes, depth):
    """`place` for a network that reads from top to bottom."""
    pending = set(nodes)

    def waits_for_reader(node):
        # A source that joins the other inputs of a new node goes after that
        # node. Any other source starts a chain of its own.
        return not any(node.inputs()) and any(
            any(feeder not in (node, None) for feeder in reader.inputs())
            for reader in node.outputs() if reader in nodes)

    waiting = [node for node in nodes if waits_for_reader(node)]
    first = sorted((node for node in nodes if node not in waiting), key=depth.get)
    for node in first + waiting:
        pending.discard(node)
        others = [one for one in network.children() if one != node and one not in pending]
        feeders = [one for one in node.inputs() if one is not None and one not in pending]
        readers = [one for one in node.outputs() if one not in pending]
        if feeders:
            # Rules 1 and 2: under the lowest input, in the first input's column.
            column = feeders[0].position()[0]
            row = min(feeder.position()[1] for feeder in feeders) - ROW_STEP
            # Rule 3: the node's own readers make room, so they do not block.
            below = graph.downstream(node)
            others = [one for one in others if one not in below]
        elif readers:
            # Rule 6: one row above, one column right of the lowest reader.
            corner = min(readers, key=_row).position()
            column, row = corner[0] + COLUMN_STEP, corner[1] + ROW_STEP
        elif others:
            # Rule 8: nothing to connect to; under the lowest node, same column.
            corner = min(others, key=_row).position()
            column, row = corner[0], corner[1] - ROW_STEP
        else:
            column, row = 0.0, 0.0
        while _occupied(column, row, others):    # rule 7
            column += COLUMN_STEP
        node.setPosition(hou.Vector2(column, row))
        for reader in readers:
            _push_down(reader, row - ROW_STEP, skip=set(nodes) - {reader})

    _align_side_branches(nodes)
    wire_dots.hang_long_wires(
        set(nodes) | {reader for node in nodes for reader in node.outputs()})


def _place_across(network, nodes):
    """`place` for a network that reads from left to right, whose nodes differ in
    height: right of the inputs, or else left of the readers, or else under the
    lowest node, and then down to the first place that is free. Readers move
    right to make room."""
    pending = set(nodes)
    for node in nodes:
        pending.discard(node)
        others = [one for one in network.children() if one != node and one not in pending]
        feeders = [one for one in node.inputs() if one in others]
        readers = [one for one in node.outputs() if one in others]
        if feeders:
            spot = hou.Vector2(max(one.position()[0] for one in feeders) + COLUMN_STEP,
                               feeders[0].position()[1])
        elif readers:
            spot = hou.Vector2(min(one.position()[0] for one in readers) - COLUMN_STEP,
                               readers[0].position()[1])
        elif others:
            spot = min(others, key=_row).position()
        else:
            spot = hou.Vector2(0.0, 0.0)
        node.setPosition(spot)
        for reader in readers:
            edge = reader.position()[0]
            short = spot[0] + COLUMN_STEP - edge
            if short > 1e-4:
                for other in graph.component(reader) - {node} - set(feeders):
                    if other.position()[0] >= edge - 1e-4:
                        other.setPosition(other.position() + hou.Vector2(short, 0.0))
        taken = [drawing.box(other) for other in others]
        while True:
            mine = drawing.box(node)
            blocker = next((one for one in taken if drawing.overlap(mine, one, ACROSS_GAP)), None)
            if blocker is None:
                break
            down = blocker[1] - mine[3] - ACROSS_GAP - 1e-3
            node.setPosition(node.position() + hou.Vector2(0.0, down))


def _row(node):
    return node.position()[1]


def _occupied(column, row, others):
    return any(abs(node.position()[0] - column) < SLOT_X and
               abs(node.position()[1] - row) < SLOT_Y for node in others)


def _push_down(reader, row, skip):
    """Move reader, and the nodes of its graph at or under its row, down so
    that reader sits at `row` (rules 1 and 3). They keep their layout, and so
    does each other graph that they would cover."""
    delta = _row(reader) - row
    if delta <= 1e-4:
        return
    top = _row(reader) + 1e-4
    moved, todo = set(), {reader}
    while todo:
        group = {node for one in todo for node in graph.component(one)
                 if node not in skip and node not in moved and _row(node) <= top}
        for node in group:
            node.setPosition(node.position() - hou.Vector2(0.0, delta))
        moved |= group
        # A node of another graph that the group now covers makes room too.
        covers = [drawing.box(node) for node in group]
        todo = {node for node in reader.parent().children()
                if node not in moved and node not in skip and _row(node) <= top
                and any(drawing.overlap(drawing.box(node), one) for one in covers)}


def _align_side_branches(nodes):
    """Rule 5: move a new side chain down so it ends one row above the node it
    feeds, when the slots on the way are free."""
    for last in nodes:
        readers = last.outputs()
        if len(readers) != 1:
            continue
        reader = readers[0]
        if abs(reader.position()[0] - last.position()[0]) < SLOT_X:
            continue                                   # same column: the trunk
        delta = _row(last) - (_row(reader) + ROW_STEP)
        if delta <= 1e-4:
            continue
        chain = [last]
        while True:
            feeders = [one for one in chain[-1].inputs() if one is not None]
            if len(feeders) != 1 or feeders[0] not in nodes or len(feeders[0].outputs()) != 1:
                break
            chain.append(feeders[0])
        others = [node for node in last.parent().children() if node not in chain]
        spots = [node.position() - hou.Vector2(0.0, delta) for node in chain]
        if any(_occupied(spot[0], spot[1], others) for spot in spots):
            continue
        for node, spot in zip(chain, spots):
            node.setPosition(spot)
