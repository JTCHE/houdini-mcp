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
CORNER = 0.25       # corner radius of a rounded wire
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
                     len(item.type().description()) * CHARACTER * 0.85)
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
    left, bottom = item.position()
    if isinstance(item, hou.NetworkDot):
        return (left, bottom)
    width, height = size(item)
    # An input of a subnet has one output and no connectors.
    count = max(len(item.outputConnectors()), 1) if isinstance(item, hou.Node) else 1
    output = min(output, count - 1)
    if not vertical(item.parent()):
        # Outputs go down the right side.
        return (left + width, bottom + height - height * (output + 0.5) / count)
    return (left + width * (output + 1) / (count + 1), bottom)


def in_point(item, index=0):
    """Where a wire enters an item."""
    left, bottom = item.position()
    if isinstance(item, hou.NetworkDot):
        return (left, bottom)
    width, height = size(item)
    count = max(len(item.inputConnectors()), 1)
    if count > 64:
        # A node with any number of inputs (Merge, Switch) spreads the wires
        # that it has over its width.
        count = max([wire.inputIndex() + 1 for wire in item.inputConnections()] + [1])
    count = min(count, 8)
    index = min(index, count - 1)
    if not vertical(item.parent()):
        # Inputs go down the left side.
        return (left, bottom + height - height * (index + 0.5) / count)
    return (left + width * (index + 1) / (count + 1), bottom + height)


def rounded(network):
    """True when the editor draws the wires of `network` as curves. Shift+S
    toggles it, and a preference sets it for new networks. The checks take
    the wires of a network that reads from left to right as straight."""
    # Before Houdini 22 a network does not tell its wire style.
    return vertical(network) and hasattr(network, "connectionDrawStyle") and \
        network.connectionDrawStyle() == hou.nodeConnectionDrawStyle.Rounded


def wire_line(points, curved):
    """The line that the editor draws through `points` (output, dots, input),
    as a list of points. A straight leg is a short stub down, a diagonal, and a
    short stub into the end. A rounded leg turns across just under its start,
    with a small corner, and turns down into its end with one wide arc: the
    across run sits near the source, not at the middle height."""
    line = [points[0]]
    for start, end in zip(points, points[1:]):
        if abs(end[0] - start[0]) >= 1e-6:
            if not curved:
                line += [(start[0], start[1] - STUB), (end[0], end[1] + STUB)]
            elif end[1] < start[1] - 1e-6:
                line += _curve_down(start, end)
            else:
                line += _curve_up(start, end)
        line.append(tuple(end))
    return line


def _quarter_turn(steps):
    return [step * math.pi / 2.0 / steps for step in range(steps + 1)]


def _curve_down(start, end):
    side = 1.0 if end[0] > start[0] else -1.0
    across, down = abs(end[0] - start[0]), start[1] - end[1]
    first = min(CORNER, across / 2.0, down / 2.0)
    level = start[1] - first
    last = min(level - end[1], across - first)
    return [(start[0] + side * first * (1 - math.cos(angle)),
             start[1] - first * math.sin(angle)) for angle in _quarter_turn(4)] + \
           [(end[0] - side * last * (1 - math.sin(angle)),
             level - last * (1 - math.cos(angle))) for angle in _quarter_turn(8)]


def _curve_up(start, end):
    """The end sits above the start: down, across at the middle, up."""
    side = 1.0 if end[0] > start[0] else -1.0
    middle = (start[1] + end[1]) / 2.0
    radius = min(CORNER, abs(end[0] - start[0]) / 2.0, abs(end[1] - start[1]) / 2.0)
    return [(start[0] + side * radius * (1 - math.cos(angle)),
             middle - radius * (1 - math.sin(angle))) for angle in _quarter_turn(4)] + \
           [(end[0] - side * radius * (1 - math.sin(angle)),
             middle + radius * (1 - math.cos(angle))) for angle in _quarter_turn(4)]
