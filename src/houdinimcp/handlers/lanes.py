"""The way of each long wire: straight down in a lane, then across into its reader
just above it. A wire between two neighbour rows needs no lane."""


class Lane:
    """The wires from one output that go down together, in the column of `anchor`: the
    source, or of a reader. With a `place` the lane is beside the items of that column,
    `line`: left of them, or under them in a network that reads from left to right, because
    the names are on the other side. 0 is the nearest place."""

    def __init__(self, source, output, anchor, line):
        self.source, self.output, self.anchor, self.line = source, output, anchor, line
        self.place = 0 if line else None
        self.readers = []      # [(reader, input index)], from top to bottom


def lanes(cells, wires):
    """The lanes of `wires`, a list of (source, output, reader, input index)."""
    standing = {}
    for item, (row, column) in cells.items():
        standing.setdefault(column, set()).add(row)
    found = {}
    for source, output, reader, index in sorted(wires, key=lambda wire: cells[wire[2]][0]):
        top, source_column = cells[source]
        bottom, reader_column = cells[reader]
        if bottom - top < 2:
            continue
        # Down the right one of the two columns, or the left one when only that is free.
        passed = range(top + 1, bottom)
        column, other = max(source_column, reader_column), min(source_column, reader_column)
        blocked = not standing[column].isdisjoint(passed)
        if blocked and standing[other].isdisjoint(passed):
            column, blocked = other, False
        if source_column == reader_column and not blocked:
            continue
        line = [item for item, cell in cells.items() if cell[1] == column] if blocked else []
        lane = found.setdefault((source, output, column, blocked), Lane(
            source, output, source if column == source_column else reader, line))
        lane.readers.append((reader, index))
    _spread([lane for lane in found.values() if lane.place is not None], cells)
    return list(found.values())


def rows(lane, cells):
    """The row where a lane starts and the row of its last reader."""
    return cells[lane.source][0], cells[lane.readers[-1][0]][0]


def _spread(beside, cells):
    """Two lanes beside one column do not touch: the longer one is further out."""
    taken = set()
    for lane in sorted(beside, key=lambda one: rows(one, cells)[1] - rows(one, cells)[0]):
        column = cells[lane.anchor][1]
        passed = range(*rows(lane, cells))
        while any((column, lane.place, row) in taken for row in passed):
            lane.place += 1
        taken.update((column, lane.place, row) for row in passed)
