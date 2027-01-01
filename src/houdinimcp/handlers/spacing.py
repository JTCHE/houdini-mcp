"""The position of each cell: how far apart the rows and the columns stand, from what
the editor draws for the items in them."""
import math

from . import drawing, lanes as lane_rules
from .drawing import COLUMN_STEP, ROW_STEP
from .wire_dots import HANG_GAP, LANE_STEP

TEXT_GAP = 0.5        # free space right of a name, and under a comment
FRAME_SIDE = 0.6      # room for the border of a network box
LINE_LANE = 0.4       # from the nodes of a line to its first lane, in a network that reads
                      # from left to right
LINE_LANE_STEP = 0.25
FRAME_TOP = 1.1       # room for its border and its title


def positions(cells, lanes, frames, vertical):
    """{item: (horizontal, vertical)} from the top left corner. `frames` is a list of the
    sets of items that stand in one network box. Each of `lanes` gets its distance from its
    column."""
    edges = [_edges(frame, cells) for frame in frames]
    extents = {item: _extent(item) for item in cells}
    _set_away(cells, extents, lanes, vertical)
    if not vertical:
        return _from_left_to_right(cells, extents, edges, lanes)
    lowest = _rows(cells, extents, edges)
    left = _columns(cells, extents, edges, lanes)
    return {item: (left[column], lowest[row]) for item, (row, column) in cells.items()}


def _set_away(cells, extents, lanes, vertical):
    """The distance of each lane from its column: past all that the editor draws for the
    items that the lanes on that side pass."""
    sides = {}
    for lane in lanes:
        if lane.side:
            sides.setdefault((cells[lane.anchor][1], lane.side), []).append(lane)
    for (column, side), group in sides.items():
        passed = {row for lane in group for row in range(*lane_rules.rows(lane, cells))}
        # Left, down, right or up of the items.
        edge = (1 + side) if vertical else (2 - side)
        reach = max(extents[item][edge] for item, cell in cells.items()
                    if cell[1] == column and cell[0] in passed | {1 + max(passed)})
        gap, step = (LINE_LANE, LINE_LANE_STEP) if not vertical else \
            (HANG_GAP if side < 0 else TEXT_GAP, LANE_STEP)
        for lane in group:
            away = reach + gap + step * lane.place
            lane.away = side * away if vertical else -side * away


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
        step += FRAME_TOP * _nested(wide for first, _, *wide in edges if first == row)
        step += FRAME_SIDE / 2 * _nested(wide for _, end, *wide in edges if end == row - 1)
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
            texts = shown.setdefault(row, {})
            texts[column] = max(texts.get(column, 0.0), lane.away)
        room[column] = max(room.get(column, 0.0), -lane.away)
    found = {0: 0.0}
    for column in range(1, 1 + max(column for _, column in cells.values())):
        place = found[column - 1] + COLUMN_STEP
        for texts in shown.values():
            if column in texts:
                place = max([place] + [found[other] + right + TEXT_GAP + room.get(column, 0.0)
                                       for other, right in texts.items() if other < column])
        place += FRAME_SIDE * _borders(edges, column, 2)
        found[column] = _snapped(place)
    return found


def _borders(edges, line, axis):
    """How many borders of network boxes stand between `line` and the line before it, one
    after the other. `axis` is 0 for rows and 2 for columns."""
    other = 2 - axis
    return _nested(edge[other:other + 2] for edge in edges if edge[axis] == line) + \
        _nested(edge[other:other + 2] for edge in edges if edge[axis + 1] == line - 1)


def _nested(spans):
    """The most spans (first, last) that share one place: boxes side by side need the room
    of one."""
    spans = list(spans)
    return max((sum(first <= place <= last for first, last in spans) for place, _ in spans),
               default=0)


def _snapped(distance):
    """Up to the next tenth, so that a rounding of Houdini changes nothing."""
    return math.ceil(distance * 10 - 0.01) / 10


def _from_left_to_right(cells, extents, edges, lanes):
    """A VOP or a Copernicus network: the same cells, turned. The nodes differ in height."""
    last_row = max(row for row, _ in cells.values())
    last_column = max(column for _, column in cells.values())
    width = [0.0] * (last_row + 1)
    down, up = [0.0] * (last_column + 1), [0.0] * (last_column + 1)
    for item, (row, column) in cells.items():
        width[row] = max(width[row], extents[item][0] + extents[item][2])
        down[column] = max(down[column], extents[item][1])
        up[column] = max(up[column], extents[item][3])
    for lane in lanes:
        line = cells[lane.anchor][1]
        down[line], up[line] = max(down[line], -lane.away), max(up[line], lane.away)
    across, height = [0.0], [0.0]
    for row in range(last_row):
        across.append(across[row] + max(COLUMN_STEP, width[row] + 2 * TEXT_GAP)
                      + FRAME_SIDE * _borders(edges, row + 1, 0))
    for column in range(last_column):
        height.append(height[column] - down[column] - up[column + 1] - TEXT_GAP
                      - FRAME_TOP * _borders(edges, column + 1, 2))
    return {item: (across[row] + extents[item][0], height[column])
            for item, (row, column) in cells.items()}
