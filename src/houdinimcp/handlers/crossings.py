"""How many wires cross in a layout, from the cells alone."""
import numpy

from . import lanes as lane_rules
from .drawing import COLUMN_STEP, ROW_STEP, STUB

NODE_WIDTH, NODE_HEIGHT = 1.0, 0.3


def segments(cells, wires):
    """An array of straight pieces (start, end, the number of the source) that the
    editor draws for `wires`, a list of (source, output, reader, input index). A network
    that reads from left to right crosses the same wires."""
    lane_of = {}
    for lane in lane_rules.lanes(cells, wires):
        lane_of.update(dict.fromkeys(lane.readers, lane))
    inputs, number = {}, {}
    for source, _, reader, index in wires:
        inputs[reader] = max(inputs.get(reader, 1), index + 1)
        number.setdefault(source, len(number))
    found = []
    for source, _, reader, index in wires:
        row, column = cells[source]
        last, end = cells[reader]
        start = (column * COLUMN_STEP + NODE_WIDTH / 2, -row * ROW_STEP - STUB)
        port = end * COLUMN_STEP + NODE_WIDTH * (index + 1) / (inputs[reader] + 1)
        stop = (port, -last * ROW_STEP + NODE_HEIGHT + STUB)
        points = [start]
        lane = lane_of.get((reader, index))
        if lane is not None:
            across = cells[lane.anchor][1] * COLUMN_STEP
            across += NODE_WIDTH / 2 if lane.place is None else -1.0 - lane.place / 2
            points += [(across, start[1] - STUB), (across, stop[1] + STUB)]
        points.append(stop)
        found += [(*first, *second, number[source])
                  for first, second in zip(points, points[1:]) if first != second]
    return numpy.array(found, dtype=float).reshape(-1, 5)


def count(pieces):
    """The pairs of pieces that cross. Two wires from one source do not count."""
    start, end, source = pieces[:, 0:2], pieces[:, 2:4], pieces[:, 4]
    along = end - start

    def side(points):
        """The side of each piece (row) that each point (column) is on."""
        return along[:, :1] * (points[:, 1] - start[:, 1:]) - \
            along[:, 1:] * (points[:, 0] - start[:, :1])

    parted = side(start) * side(end) < -1e-9
    return int((parted & parted.T & (source[:, None] != source)).sum()) // 2
