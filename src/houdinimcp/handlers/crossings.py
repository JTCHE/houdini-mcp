"""How many wires cross in a layout, from the cells alone."""
import numpy

from . import lanes as lane_rules
from .drawing import COLUMN_STEP, NODE_HEIGHT, NODE_WIDTH, ROW_STEP, TURN

ABOVE_READER = 0.5
# Two runs on one level read as one wire when they share more than this. The round corners
# of two wires take up less.
SHARED = 0.35


def segments(cells, wires, vertical):
    """An array of the level and upright pieces (start, end, the number of the source, the
    number of the reader) that the editor draws for `wires`, a list of (source, output,
    reader, input index). A network that reads from left to right has the same pieces,
    turned."""
    lane_of = {}
    for lane in lane_rules.lanes(cells, wires):
        lane_of.update(dict.fromkeys(lane.readers, lane))
    inputs, number = {}, {}
    for source, _, reader, index in wires:
        inputs[reader] = max(inputs.get(reader, 1), index + 1)
        number.setdefault(source, len(number))
        number.setdefault(reader, len(number))
    found = []
    for source, _, reader, index in wires:
        row, column = cells[source]
        last, end = cells[reader]
        level = -row * ROW_STEP - TURN
        stop = -last * ROW_STEP + NODE_HEIGHT
        port = end * COLUMN_STEP + NODE_WIDTH * (index + 1) / (inputs[reader] + 1)
        points = [(column * COLUMN_STEP + NODE_WIDTH / 2, level)]
        lane = lane_of.get((reader, index))
        if lane is not None and (lane.place is not None or lane.anchor == source):
            across = cells[lane.anchor][1] * COLUMN_STEP
            if lane.place is None:
                across += NODE_WIDTH / 2
            elif vertical:
                across -= 1.0 + lane.place / 2
            else:
                across += NODE_WIDTH + 1.0 + lane.place / 2
            points += [(across, level), (across, stop + ABOVE_READER)]
        points += [(port, points[-1][1]), (port, stop)]
        found += [(*first, *second, number[source], number[reader])
                  for first, second in zip(points, points[1:]) if first != second]
    return numpy.array(found, dtype=float).reshape(-1, 6)


def count(pieces):
    """The pairs of pieces that cross, or that run on top of each other. Two wires from
    one source do not count, and two wires into one reader can share a run."""
    start, end, source, reader = pieces[:, 0:2], pieces[:, 2:4], pieces[:, 4], pieces[:, 5]
    along = end - start

    def side(points):
        """The side of each piece (row) that each point (column) is on."""
        return along[:, :1] * (points[:, 1] - start[:, 1:]) - \
            along[:, 1:] * (points[:, 0] - start[:, :1])

    parted = side(start) * side(end) < -1e-9
    low, high = numpy.minimum(start, end)[:, 0], numpy.maximum(start, end)[:, 0]
    shared = numpy.minimum(high[:, None], high) - numpy.maximum(low[:, None], low) > SHARED
    shared &= abs(start[:, 1, None] - start[:, 1]) < 1e-6
    shared &= reader[:, None] != reader
    return int((((parted & parted.T) | shared) & (source[:, None] != source)).sum()) // 2
