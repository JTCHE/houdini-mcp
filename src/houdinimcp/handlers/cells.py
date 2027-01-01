"""The cell (row, column) of each item of a network, from the graph alone: the wires, the
network boxes and the names. Where the items are now changes nothing, so a
network has one layout, and a second run moves nothing."""
import math
import re

from . import columns as column_rules
from . import lanes as lane_rules
from . import rows as row_rules

# The most work for one network (see lanes.plan).
SEARCH = 12_000_000
FREE_ROWS = 6_000_000


def cells(items, wires, frame_of, results, vertical):
    """{item: (row, column)}. `wires` is a list of (source, output, reader, input
    index). `frame_of` gives the network box of an item or of a box: a box is one block, and no other item
    comes inside it. `results` are the Output nodes."""
    # The search reads each item very often, and a number is much faster than a hou object.
    number, members = {None: None}, {None: []}
    for item in sorted(items, key=_natural):
        member, frame = item, frame_of(item)
        while True:
            one = number.setdefault(member, len(number))
            inside = members.setdefault(number.setdefault(frame, len(number)), [])
            if one in inside:
                break
            inside.append(one)
            if frame is None:
                break
            member, frame = frame, frame_of(frame)
    found = _arranged(None, members,
                      [(number[source], output, number[reader], index)
                       for source, output, reader, index in wires],
                      [number[item] for item in results], vertical)
    return {item: found[number[item]] for item in items}


def _natural(item):
    """box2 comes before box10."""
    return [(part.isdigit(), int(part) if part.isdigit() else 0, part)
            for part in re.split(r"(\d+)", item.name().lower())]


def _arranged(frame, members, wires, results, vertical):
    """The cells of all the items in a box, at any depth."""
    blocks = members[frame]
    inner = {block: _arranged(block, members, wires, results, vertical) if block in members
             else {block: (0, 0)} for block in blocks}
    block_of = {item: block for block in blocks for item in inner[block]}
    heights = {block: 1 + max(row for row, _ in inner[block].values()) for block in blocks}
    widths = {block: 1 + max(column for _, column in inner[block].values()) for block in blocks}

    def rank(wire):
        _, _, reader, index = wire
        row, column = inner[block_of[reader]][reader]
        return column, row, index

    entering = sorted((wire for wire in wires if wire[2] in block_of and
                       block_of.get(wire[0]) != block_of[wire[2]]), key=rank)
    main = {}
    for source, _, reader, _ in entering:
        main.setdefault(block_of[reader], block_of.get(source))
    joined = _without_loops(blocks, [(block_of[source], block_of[reader])
                                     for source, _, reader, _ in entering if source in block_of])
    # A main input from another box, or from a loop, gives no column here.
    main = {block: source for block, source in main.items() if (source, block) in joined}
    ends = {block_of[item] for item in results if item in block_of}
    groups = _groups(blocks, joined)
    found, right = {}, 0
    for group in groups:
        if len(group) == 1 and not joined_to(group[0], joined) and group[0] not in members:
            continue
        inside = [wire for wire in joined if wire[0] in group]
        standing = set(group)
        mine = [wire for wire in wires if block_of.get(wire[0]) in standing
                and block_of.get(wire[2]) in standing]

        def spread(row, column):
            first = min(column.values())
            return {item: (row[block] + inner_row, column[block] - first + inner_column)
                    for block in group for item, (inner_row, inner_column) in inner[block].items()}

        def placed(loose, allowed, start):
            row = row_rules.rows(group, inside, heights, loose)
            column, crossed, work, order = column_rules.columns(
                group, inside, main, ends, row, heights, widths,
                lambda column: lane_rules.plan(spread(row, column), mine, vertical)[1:],
                allowed, start)
            return crossed, work, order, (row, column)

        row, column = _with_free_rows(placed, dict.fromkeys(inside), len(mine) / len(wires))
        for item, (item_row, item_column) in spread(row, column).items():
            found[item] = (item_row, right + item_column)
        # An empty column between two graphs.
        right = 2 + max(column for _, column in found.values())
    loose = [item for item in blocks if item not in found and item not in members]
    across = math.ceil(math.sqrt(len(loose)))
    for number, item in enumerate(loose):
        found[item] = (number // across, right + number % across)
    return found


def _with_free_rows(placed, wires, part):
    """The best (rows, columns). A wire gets one more free row when that lets others pass
    without a crossing. `placed` gives (crossings, work, order, (rows, columns)) for the
    wires that have a free row, the work allowed and the order to start from. `part` is
    the part of the work of the network that this graph can use."""
    loose, allowed = frozenset(), FREE_ROWS * part
    crossed, _, order, best = placed(loose, SEARCH * part, None)
    work, share, better = 0, allowed // (2 * len(wires) + 1), True
    while better and crossed:
        better = False
        for wire in wires:
            if work > allowed or not crossed:
                break
            if wire in loose:
                continue
            now, spent, other_order, other = placed(loose | {wire}, share, order)
            work += spent
            if now < crossed:
                crossed, order, best, better = now, other_order, other, True
                loose |= {wire}
    return best


def joined_to(block, wires):
    return any(block in wire for wire in wires)


def _without_loops(blocks, wires):
    """The wires without those that close a loop."""
    readers = {block: [] for block in blocks}
    for source, reader in wires:
        readers[source].append(reader)
    done, path, closing = set(), {}, set()
    for start in blocks:
        todo = [] if start in done else [(start, iter(readers[start]))]
        path = {start}
        while todo:
            block, rest = todo[-1]
            reader = next(rest, None)
            if reader is None:
                todo.pop()
                path.discard(block)
                done.add(block)
            elif reader in path:
                closing.add((block, reader))
            elif reader not in done:
                path.add(reader)
                todo.append((reader, iter(readers[reader])))
    return [wire for wire in wires if wire not in closing]


def _groups(blocks, wires):
    """The connected graphs, the largest first."""
    near = {block: [] for block in blocks}
    for source, reader in wires:
        near[source].append(reader)
        near[reader].append(source)
    groups, seen = [], set()
    for start in blocks:
        if start in seen:
            continue
        group = [start]
        seen.add(start)
        for block in group:
            for other in near[block]:
                if other not in seen:
                    seen.add(other)
                    group.append(other)
        groups.append([block for block in blocks if block in set(group)])
    return sorted(groups, key=len, reverse=True)
