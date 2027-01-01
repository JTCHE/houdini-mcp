"""A wire that runs more than two rows down its own column hangs on dots
left of the column: the names and the flags are on the right."""
import hou

from . import drawing, graph
from .drawing import ROW_STEP, SLOT_X

HANG_GAP = 1.2      # from the left edge of a column to its first dot lane
LANE_STEP = 0.5     # between two dot lanes left of one column


def passed_nodes(source, reader, dots, children):
    """The nodes of the column that a wire passes when it runs more than two
    rows down one column with no dots, else []. Such a wire reads as part of
    the column."""
    if dots or not drawing.vertical(source.parent()):
        return []
    column, top = source.position()
    reader_column, bottom = reader.position()
    if abs(reader_column - column) >= SLOT_X / 2 or top - bottom < ROW_STEP * 2.5:
        return []
    return [node for node in children if node not in (source, reader)
            and abs(node.position()[0] - column) < SLOT_X / 2
            and bottom < node.position()[1] < top]


def hang_long_wires(readers):
    """Put each long wire into `readers` (see passed_nodes) on a dot above the reader, and
    a straight wire also on one under the source. A longer wire takes a lane further left,
    so the lanes nest and never cross."""
    readers = [node for node in readers if isinstance(node, hou.Node)]
    if not readers:
        return
    network = readers[0].parent()
    children = network.children()
    long_wires = [(source, output, reader, index)
                  for source, output, reader, index, dots in graph.wires(readers)
                  if passed_nodes(source, reader, dots, children)]
    for source, output, reader, index in sorted(
            long_wires, key=lambda wire: wire[0].position()[1] - wire[2].position()[1]):
        column, top = source.position()
        bottom = reader.position()[1]
        lane = column - HANG_GAP
        while any(abs(dot.position()[0] - lane) < LANE_STEP / 2
                  and bottom - 1 < dot.position()[1] < top + 1
                  for dot in network.networkDots()):
            lane -= LANE_STEP
        lower = network.createNetworkDot()
        if drawing.rounded(network):
            lower.setInput(source, output)
        else:
            upper = network.createNetworkDot()
            upper.setInput(source, output)
            upper.setPosition(hou.Vector2(lane, top - ROW_STEP * 0.4))
            lower.setInput(upper)
        lower.setPosition(hou.Vector2(lane, bottom + drawing.size(reader)[1] + ROW_STEP * 0.45))
        reader.setInput(index, lower)
