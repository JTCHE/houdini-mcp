"""The position of each cell: how far apart the rows and the columns stand, from what
the editor draws for the items in them."""
import math

from . import drawing, lanes as lane_rules
from .drawing import COLUMN_STEP, ROW_STEP
from .wire_dots import HANG_GAP, LANE_STEP

TEXT_GAP = 0.5        # free space right of a name, and under a comment
FRAME_SIDE = 0.6      # room for the border of a network box
LINE_LANE = 0.4       # from the top of a line to its first lane, in a network that reads
                      # from left to right
LINE_LANE_STEP = 0.25
FRAME_TOP = 1.1       # room for its border and its title


def positions(cells, lanes, frames, vertical):
    """{item: (horizontal, vertical)} from the top left corner. `frames` is a list of the
    sets of items that stand in one network box."""
    edges = [_edges(frame, cells) for frame in frames]
    if not vertical:
        return _from_left_to_right(cells, edges, lanes)
    extents = {item: _extent(item) for item in cells}
    lowest = _rows(cells, extents, edges)
    left = _columns(cells, extents, edges, lanes)
    return {item: (left[column], lowest[row]) for item, (row, column) in cells.items()}


def lane_offset(lane):
    """How far left of its column a lane stands."""
    return HANG_GAP + LANE_STEP * lane.place


def line_offset(lane):
    """How far above its line a lane stands, in a network that reads from left to right."""
    return LINE_LANE + LINE_LANE_STEP * lane.place


def _extent(item):
    """How far the drawing of an item goes left, down, right and up of its position."""
    left, bottom = item.position()
    box = drawing.box(item)
    return left - box[0], bottom - box[1], box[2] - left, box[3] - bottom


def _edges(frame, cells):
    rows = [cells[item][0] for item in frame]
    columns = [cells[item][1] for item in frame]
    return min(rows), max(rows), min(columns), max(columns)


def _rows(cells, extents, edges):
    """{row: the vertical position of its items}."""
    last = max(row for row, _ in cells.values())
    down, up = [0.0] * (last + 1), [0.0] * (last + 1)
    for item, (row, _) in cells.items():
        down[row] = max(down[row], extents[item][1])
        up[row] = max(up[row], extents[item][3])
    found = {0: 0.0}
    for row in range(1, last + 1):
        step = max(ROW_STEP, down[row - 1] + up[row] + TEXT_GAP)
        step += FRAME_TOP * sum(first == row for first, _, _, _ in edges)
        step += FRAME_SIDE / 2 * sum(end == row - 1 for _, end, _, _ in edges)
        found[row] = found[row - 1] - _snapped(step)
    return found


def _columns(cells, extents, edges, lanes):
    """{column: the horizontal position of its items}. A long name only pushes away what
    stands next to it, in its own row."""
    shown = {}      # row -> {column: how far the text there goes right}
    for item, (row, column) in cells.items():
        shown.setdefault(row, {})[column] = extents[item][2]
    room = {}
    for lane in lanes:
        # A lane takes room in the rows that it passes.
        column = cells[lane.anchor][1]
        for row in range(*lane_rules.rows(lane, cells)):
            shown.setdefault(row, {}).setdefault(column, 0.0)
        if lane.place is not None:
            room[column] = max(room.get(column, 0.0), lane_offset(lane))
    found = {0: 0.0}
    for column in range(1, 1 + max(column for _, column in cells.values())):
        place = found[column - 1] + COLUMN_STEP
        for texts in shown.values():
            if column in texts:
                place = max([place] + [found[other] + right + TEXT_GAP + room.get(column, 0.0)
                                       for other, right in texts.items() if other < column])
        place += FRAME_SIDE * sum((first == column) + (end == column - 1)
                                  for _, _, first, end in edges)
        found[column] = _snapped(place)
    return found


def _snapped(distance):
    """Up to the next tenth, so that a rounding of Houdini changes nothing."""
    return math.ceil(distance * 10 - 0.01) / 10


def _from_left_to_right(cells, edges, lanes):
    """A VOP or a Copernicus network: the same cells, turned. The nodes differ in height."""
    sizes = {item: drawing.box(item) for item in cells}
    sizes = {item: (box[2] - box[0], box[3] - box[1]) for item, box in sizes.items()}
    across, down = {0: 0.0}, {0: 0.0}
    room = {}
    for lane in lanes:
        if lane.place is not None:
            line = cells[lane.anchor][1]
            room[line] = max(room.get(line, 0.0), line_offset(lane))
    for row in range(1, 1 + max(row for row, _ in cells.values())):
        width = max((sizes[item][0] for item, cell in cells.items() if cell[0] == row - 1),
                    default=0.0)
        across[row] = across[row - 1] + max(COLUMN_STEP, width + 2 * TEXT_GAP) + FRAME_SIDE * sum(
            (first == row) + (end == row - 1) for first, end, _, _ in edges)
    for column in range(1, 2 + max(column for _, column in cells.values())):
        height = max((sizes[item][1] for item, cell in cells.items() if cell[1] == column - 1),
                     default=0.0)
        down[column] = down[column - 1] - height - TEXT_GAP - room.get(column, 0.0) - FRAME_TOP * sum(
            (first == column) + (end == column - 1) for _, _, first, end in edges)
    # A position is the lower left corner, and the tops of one line stand level.
    return {item: (across[row], down[column] - drawing.size(item)[1])
            for item, (row, column) in cells.items()}
