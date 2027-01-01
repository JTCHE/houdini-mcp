"""The cell (row, column) of each item of a network, from the graph alone: the wires, the
network boxes and the names. Where the items are now changes nothing, so a
network has one layout, and a second run moves nothing."""
import math
import re

from . import columns as column_rules
from . import rows as row_rules


def cells(items, wires, frame_of, results, ports_up):
    """{item: (row, column)}. `wires` is a list of (source, reader, input index).
    `frame_of` gives the network box of an item or of a box: a box is one block, and no other item
    comes inside it. `results` are the Output nodes."""
    members = {None: []}
    for item in sorted(items, key=_natural):
        member, frame = item, frame_of(item)
        while member not in members.setdefault(frame, []):
            members[frame].append(member)
            if frame is None:
                break
            member, frame = frame, frame_of(frame)
    return _arranged(None, members, wires, results, ports_up)


def _natural(item):
    """box2 comes before box10."""
    return [(part.isdigit(), int(part) if part.isdigit() else 0, part)
            for part in re.split(r"(\d+)", item.name().lower())]


def _arranged(frame, members, wires, results, ports_up):
    """The cells of all the items in a box, at any depth."""
    blocks = members[frame]
    inner = {block: _arranged(block, members, wires, results, ports_up) if block in members
             else {block: (0, 0)} for block in blocks}
    block_of = {item: block for block in blocks for item in inner[block]}
    heights = {block: 1 + max(row for row, _ in inner[block].values()) for block in blocks}
    widths = {block: 1 + max(column for _, column in inner[block].values()) for block in blocks}

    def rank(wire):
        source, reader, index = wire
        row, column = inner[block_of[reader]][reader]
        return column, row, index

    entering = sorted((wire for wire in wires if wire[1] in block_of and
                       block_of.get(wire[0]) != block_of[wire[1]]), key=rank)
    main = {}
    for source, reader, _ in entering:
        main.setdefault(block_of[reader], block_of.get(source))
    joined = _without_loops(blocks, [(block_of[source], block_of[reader])
                                     for source, reader, _ in entering if source in block_of])
    # A main input from another box, or from a loop, gives no column here.
    main = {block: source for block, source in main.items() if (source, block) in joined}
    ends = {block_of[item] for item in results if item in block_of}
    groups = _groups(blocks, joined)
    found, right = {}, 0
    for group in groups:
        if len(group) == 1 and not joined_to(group[0], joined) and group[0] not in members:
            continue
        inside = [wire for wire in joined if wire[0] in group]
        row = row_rules.rows(group, inside, heights)
        column = column_rules.columns(group, inside, main, ends, row, heights, widths,
                                      ports_up)
        for block in group:
            for item, (inner_row, inner_column) in inner[block].items():
                found[item] = (row[block] + inner_row, right + column[block] + inner_column)
        # An empty column between two graphs.
        right = 2 + max(column for _, column in found.values())
    loose = [item for item in blocks if item not in found and item not in members]
    across = math.ceil(math.sqrt(len(loose)))
    for number, item in enumerate(loose):
        found[item] = (number // across, right + number % across)
    return found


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
