"""The way of each long wire: straight down in a lane, then across into its reader just
above it, or across just under the last item in its way and down to its reader. A wire
between two neighbour rows needs no lane. Of all the ways that are free, a wire takes the
one that crosses the fewest wires."""
from . import crossings
from .drawing import COLUMN_STEP, NODE_HEIGHT, NODE_WIDTH, ROW_STEP, TURN

ABOVE_READER, NEST = 0.2, 0.25      # where a wire turns into its reader
UNDER_ITEM = 0.35                   # where it turns under the wires of the last item
WIRE = 200                          # the work for one way, next to that of one pair
BESIDE = 1.0                        # from the middle of a column to the lanes beside it


class Lane:
    """The wires from one output that go down together, in the column of `anchor`: the
    source, or a reader. `side` is 0 in the column itself, -1 left of its items and 1 right
    of them (above and under them in a network that reads from left to right). Beside a
    column, `place` counts the lanes from the inside out. A lane that ends before its
    reader turns under the item `passed`."""

    def __init__(self, source, output, anchor, side, passed):
        self.source, self.output, self.anchor, self.side = source, output, anchor, side
        self.passed = passed
        self.place = 0
        self.away = 0.0        # from the anchor to the lane (see spacing)
        self.readers = []      # [(reader, input index)], from top to bottom


def lanes(cells, wires, vertical):
    """The lanes of `wires`, a list of (source, output, reader, input index)."""
    found = {}
    standing = {cell: item for item, cell in cells.items()}
    for (source, output, reader, index), way in zip(wires, plan(cells, wires, vertical)[0]):
        if way is not None:
            column, side, turn = way
            lane = found.setdefault((source, output, *way), Lane(
                source, output, source if column == cells[source][1] else reader, side,
                standing.get((turn, cells[reader][1]))))
            lane.readers.append((reader, index))
    for lane in found.values():
        lane.readers.sort(key=lambda pair: cells[pair[0]][0])
    _spread([lane for lane in found.values() if lane.side], cells)
    return list(found.values())


def rows(lane, cells):
    """The row where a lane starts and the row that it ends above."""
    end = cells[lane.passed][0] + 1 if lane.passed else cells[lane.readers[-1][0]][0]
    return cells[lane.source][0], end


def plan(cells, wires, vertical):
    """([the way of each wire: None, or (column, side, the row under which it turns, or
    None to turn above its reader)], the crossings, the width of the
    wires, the work that it took)."""
    if not wires:
        return [], 0, 0.0, 0
    standing = {}
    for item, (row, column) in cells.items():
        standing.setdefault(column, set()).add(row)
    size = (1 + max(row for row, _ in cells.values()), 1 + max(standing))
    inputs, number = {}, {item: number for number, item in enumerate(cells)}
    for _, _, reader, index in wires:
        inputs[reader] = max(inputs.get(reader, 1), index + 1)
    ways, paths, sources, readers, choices = [], [], [], [], []
    for wire in wires:
        source, _, reader, index = wire
        port = (index + 1) / (inputs[reader] + 1)
        choices.append([])
        for way in _ways(cells[source], cells[reader], standing, vertical):
            choices[-1].append(len(ways))
            ways.append(way)
            paths.append(_path(cells[source], cells[reader], index, port, way, size))
            sources.append(number[source])
            readers.append(number[reader])
    chosen, crossed = crossings.choose(crossings.table(paths, sources, readers), choices)
    width = sum(abs(second[0] - first[0]) for row in chosen
                for first, second in zip(paths[row], paths[row][1:]))
    return [ways[row] for row in chosen], crossed, width, len(paths) * (len(paths) + WIRE)


def _ways(start, end, standing, vertical):
    """The ways from a cell to a cell, the best looking first."""
    (top, source_column), (bottom, reader_column) = start, end
    if bottom - top < 2:
        return [None]
    passed = range(top + 1, bottom)
    columns = sorted({source_column, reader_column}, reverse=True)
    free = [column for column in columns if standing[column].isdisjoint(passed)]
    if free and source_column == reader_column:
        return [None]
    # The names are right of the nodes, or above them.
    sides = (-1, 1) if vertical else (1, -1)
    found = [(column, 0, None) for column in free] + \
        [(column, side, None) for column in columns for side in sides]
    turn = max(standing[reader_column].intersection(passed), default=None)
    if turn is not None and turn < bottom - 1:
        for column in columns:
            clear = standing[column].isdisjoint(range(top + 1, turn + 1))
            found += [(column, side, turn) for side in ((0,) if clear else sides)]
    return found


def _path(start, end, index, port, way, size):
    """The corners of a wire as the editor draws it, in the steps of the grid. A longer
    lane stands further out, and turns lower into its reader: higher up, it would cross the
    lanes further in."""
    (top, source_column), (bottom, reader_column) = start, end
    middle = source_column * COLUMN_STEP + NODE_WIDTH / 2
    under = -top * ROW_STEP - TURN
    last = reader_column * COLUMN_STEP + NODE_WIDTH * port
    above = -bottom * ROW_STEP + NODE_HEIGHT
    if way is None or way == (reader_column, 0, None) != (source_column, 0, None):
        return [(middle, under), (last, under), (last, above)]
    column, side, turn = way
    end = bottom if turn is None else turn + 1
    across = column * COLUMN_STEP + NODE_WIDTH / 2
    if side:
        # The order of `_spread`.
        nearer = (1 / (index + 1) if side < 0 else index / (index + 1)) / 2 + top * 1e-4
        across += side * (BESIDE + (end - top + nearer) / (size[0] + 1))
    low = above + ABOVE_READER if turn is None else -turn * ROW_STEP - TURN - UNDER_ITEM
    low += NEST * (1 - abs(across - last) / ((size[1] + 1) * COLUMN_STEP))
    return [(middle, under), (across, under), (across, low), (last, low), (last, above)]


def _spread(beside, cells):
    """Two lanes on one side of a column do not touch: the longer one is further out. Of
    two lanes that are as long, the one into the nearer input is further out, and then the
    one that starts lower."""
    def length(lane):
        first, last = rows(lane, cells)
        return last - first, lane.side * lane.readers[-1][1], first

    taken = set()
    for lane in sorted(beside, key=length):
        column = cells[lane.anchor][1]
        passed = range(*rows(lane, cells))
        while any((column, lane.side, lane.place, row) in taken for row in passed):
            lane.place += 1
        taken.update((column, lane.side, lane.place, row) for row in passed)
