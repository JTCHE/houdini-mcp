"""What the network editor draws for a node, a dot and a wire, and the grid
that the layout puts them on. Measured on screen grabs of Houdini."""
import math

import hou

COLUMN_STEP = 3.6   # horizontal distance between two nodes in the same row;
                    # wide enough that a node name does not cover its neighbour
ROW_STEP = 1.3      # vertical distance between two rows
SLOT_X = COLUMN_STEP * 0.9   # two nodes closer than this in x and y share a slot
SLOT_Y = ROW_STEP * 0.9
CHARACTER = 0.1     # width of one character of drawn text
LINE = 0.25         # height of one line of drawn text
TYPE_LABEL = 0.2    # height of the node type label above the name
STUB = 0.12         # the vertical ends of a straight wire
CORNER = 0.25       # radius of the first corner of a rounded wire
TURN = 0.35         # from the start of a rounded wire down to its run across
PORT = 0.085        # from a node to its connector
NODE_WIDTH, NODE_HEIGHT = 1.0, 0.3
# In a network that reads from left to right, a node hangs around its position, and its
# connectors go down its sides. A Copernicus node has them under its picture.
LINE_NODE_LEFT, LINE_NODE_RIGHT, LINE_NODE_TOP = 0.3, 1.3, 0.3
LINE_PORT, PICTURE_PORT, LINE_PORT_STEP = 0.405, 1.405, 0.15
# The editor draws at most this many characters of a comment or path line.
TRUNCATE = 40
# The parameter whose value a node type draws under its name.
DESCRIPTIVE = {"object_merge": "objpath1", "file": "file", "filecache": "file",
               "alembic": "fileName", "filemerge": "file", "rop_geometry": "sopoutput",
               "usdimport": "filepath1", "sopimport": "soppath", "fetch": "source",
               "objectmerge": "objpath1"}


def vertical(network):
    """False for a VOP or a Copernicus network, which reads from left to right."""
    return network.childTypeCategory().name() not in ("Vop", "Cop")


def size(item):
    if isinstance(item, hou.NetworkDot):
        return hou.Vector2(0.1, 0.1)
    return item.size()


def text_lines(node):
    """The lines that the editor draws right of a node: name, comment, path."""
    if not isinstance(node, hou.Node):
        return []
    lines = []
    if node.isGenericFlagSet(hou.nodeFlag.DisplayComment):
        lines += node.comment().splitlines()
    name = DESCRIPTIVE.get(node.type().name().split("::")[0])
    parameter = node.parm(name) if name else None
    if parameter is not None:
        try:
            # The editor shows the raw text: $F4 stays $F4.
            text = parameter.unexpandedString()
        except hou.Error:
            text = parameter.evalAsString()
        # The editor shows only the file name of a file path.
        if parameter.parmTemplate().stringType() == hou.stringParmType.FileReference:
            text = text.replace("\\", "/").rsplit("/", 1)[-1]
        if text:
            lines.append(text)
    return [node.name()] + [line if len(line) <= TRUNCATE else line[:TRUNCATE - 3] + "..."
                            for line in lines]


def shape(item):
    """[left, bottom, right, top] of the node itself, without its text: what a
    wire must not pass behind."""
    left, bottom = item.position()
    width, height = size(item)
    if isinstance(item, hou.Node):
        if not vertical(item.parent()):
            top = bottom + LINE_NODE_TOP
            return [left - LINE_NODE_LEFT, top - height, left + LINE_NODE_RIGHT, top]
        # size() is that of the widest node shape.
        width, height = NODE_WIDTH, NODE_HEIGHT
    return [left, bottom, left + width, bottom + height]


def box(item):
    """[left, bottom, right, top] of all that the editor draws for an item,
    text included."""
    left, bottom, right, top = shape(item)
    lines = text_lines(item)
    if not lines:
        return [left, bottom, right, top]
    if item.parent().childTypeCategory() == hou.vopNodeTypeCategory():
        # A VOP node shows its name in its title bar.
        return [left, bottom, max(right, left + len(lines[0]) * CHARACTER), top + LINE]
    # The type label sits above the name, in a smaller font.
    text_width = max(max(len(line) for line in lines) * CHARACTER,
                     len(item.type().description()) * CHARACTER * 0.95)
    return [left, min(bottom, top - LINE * len(lines)), right + 0.1 + text_width,
            top + TYPE_LABEL]


def gap(first, second):
    """The distance between two boxes, 0 when they touch."""
    return math.hypot(max(0.0, first[0] - second[2], second[0] - first[2]),
                      max(0.0, first[1] - second[3], second[1] - first[3]))


def overlap(first, second, margin=0.0):
    return first[0] < second[2] + margin and second[0] < first[2] + margin and \
        first[1] < second[3] + margin and second[1] < first[3] + margin


def crosses(start, end, rectangle):
    """True when the segment from start to end passes through the rectangle."""
    enter, leave = 0.0, 1.0
    for axis in (0, 1):
        delta = end[axis] - start[axis]
        low = rectangle[axis] - start[axis]
        high = rectangle[axis + 2] - start[axis]
        if abs(delta) < 1e-12:
            if low > 0 or high < 0:
                return False
            continue
        near, far = sorted((low / delta, high / delta))
        enter, leave = max(enter, near), min(leave, far)
    return leave - enter > 1e-6


def out_point(item, output=0):
    """Where a wire leaves an item."""
    if isinstance(item, hou.NetworkDot):
        return tuple(item.position())
    left, bottom, right, top = shape(item)
    if not vertical(item.parent()):
        return (right, _line_port(item, output))
    # An input of a subnet has one output and no connectors.
    count = max(len(item.outputConnectors()), 1) if isinstance(item, hou.Node) else 1
    return (left + (right - left) * (min(output, count - 1) + 1) / (count + 1), bottom - PORT)


def in_point(item, index=0):
    """Where a wire enters an item."""
    if isinstance(item, hou.NetworkDot):
        return tuple(item.position())
    left, bottom, right, top = shape(item)
    if not vertical(item.parent()):
        return (left, _line_port(item, index))
    count = max(len(item.inputConnectors()), 1)
    if count > 64:
        # A node with any number of inputs (Merge, Switch) spreads the wires
        # that it has over its width.
        count = max([wire.inputIndex() + 1 for wire in item.inputConnections()] + [1])
    count = min(count, 8)
    return (left + (right - left) * (min(index, count - 1) + 1) / (count + 1), top + PORT)


def _line_port(item, index):
    """The height of a connector in a network that reads from left to right."""
    _, bottom, _, top = shape(item)
    first = PICTURE_PORT if item.parent().childTypeCategory().name() == "Cop" else LINE_PORT
    return max(bottom, top - first - LINE_PORT_STEP * index)


def rounded(network):
    """True when the editor draws the wires of `network` as curves. Shift+S toggles it, and
    the wire style theme sets it for new networks."""
    return network.userData("wirestyle") == "rounded"


def wire_line(points, network):
    """The line that the editor draws in `network` through `points` (output, dots, input),
    as a list of points. A straight leg is a short stub, a diagonal, and a short stub into
    the end. A rounded leg turns across just after its start, and goes down to its end in
    the column of the end, so it needs no dot under its start."""
    leg = _curve if rounded(network) else _diagonal
    if not vertical(network):
        # The same line, turned: from left to right is from top to bottom.
        points = [(height, -along) for along, height in points]
    line = [tuple(points[0])]
    for start, end in zip(points, points[1:]):
        if abs(end[0] - start[0]) >= 1e-6:
            line += leg(start, end)
        line.append(tuple(end))
    return line if vertical(network) else [(-down, across) for across, down in line]


def _diagonal(start, end):
    return [(start[0], start[1] - STUB), (end[0], end[1] + STUB)]


def _curve(start, end):
    across, down = abs(end[0] - start[0]), start[1] - end[1]
    if down <= 0:
        # The end is above the start: down, up at the middle, and down into the end.
        middle = (start[0] + end[0]) / 2
        low, high = start[1] - TURN, end[1] + TURN
        corners = [start, (start[0], low), (middle, low), (middle, high), (end[0], high), end]
        return _rounded_corners(corners, [min(CORNER, across / 4, (high - low) / 2)] * 4)
    level = start[1] - min(TURN, down / 2)
    left = level - end[1]
    first = min(CORNER, across / 2)
    wide = min(left, across - first, max(across / 2, left / 3))
    return _rounded_corners([start, (start[0], level), (end[0], level), end], [first, wide])


def _rounded_corners(corners, radii):
    """The points of a line with an arc in place of each inner corner."""
    line = []
    for before, corner, after, radius in zip(corners, corners[1:], corners[2:], radii):
        sides = [math.dist(corner, other) for other in (before, after)]
        radius = min(radius, *sides)
        if radius < 1e-6:
            line.append(corner)
            continue
        first, last = ([(other[axis] - corner[axis]) / side for axis in (0, 1)]
                       for side, other in zip(sides, (before, after)))
        line += [tuple(corner[axis] + radius * (first[axis] * (1 - math.sin(angle))
                                                + last[axis] * (1 - math.cos(angle)))
                       for axis in (0, 1)) for angle in
                 (step * math.pi / 16 for step in range(9))]
    return line
