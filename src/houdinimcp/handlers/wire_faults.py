"""The faults of the wires of a network, as the editor draws them."""
import itertools

import hou

from . import drawing, graph, layout, wire_dots
from .drawing import SLOT_X


def problems(network, children, mine):
    """A node above its input, a long wire with no dots, dots on the names, a
    wire behind a node, and two wires on top of each other."""
    faults = []
    vertical = drawing.vertical(network)
    shapes = {node: drawing.shape(node) for node in children}
    for source, output, reader, index, dots in graph.wires(children):
        # A wire of other nodes still counts when one of `mine` is in its way.
        ends = reader in mine or source in mine
        wire = f"the wire {source.name()} -> {reader.name()}"
        column, row = source.position()
        if ends and vertical and not dots and reader.position()[1] > row - 0.2:
            faults.append(f"{reader.name()} is not below its input {source.name()}")
        passed = wire_dots.passed_nodes(source, reader, dots, children)
        if passed and (ends or mine.intersection(passed)):
            faults.append(f"{wire} runs down its column past {passed[0].name()}: hang it on "
                          + ("" if drawing.rounded(network) else
                             f"a dot left of the column under {source.name()}, and on ")
                          + f"a dot left of the column just above {reader.name()}")
        if ends and vertical and abs(reader.position()[0] - column) < SLOT_X / 2 and \
                any(dot.position()[0] > drawing.shape(source)[2] for dot in dots):
            faults.append(f"the dots of {wire} lie right of the column, on the node names: put "
                          f"the dot lane left of it")
        line = drawing.wire_line(
            [drawing.out_point(source, output)] + [dot.position() for dot in reversed(dots)] +
            [drawing.in_point(reader, index)], network)
        behind = next((node for start, end in zip(line, line[1:])
                       for node, shape in shapes.items()
                       if node not in (source, reader) and (ends or node in mine)
                       and drawing.crosses(start, end, shape)), None)
        if behind is not None:
            faults.append(f"{wire} passes behind {behind.name()}")
    shared = [f"the wires into {_label(one)} and {_label(other)} run on top of each other"
              for one, other in _overlaps(network, children) if one in mine or other in mine]
    # In the standard layout nobody can part them: it has the fewest already.
    return faults if shared and layout.is_standard(network) else faults + shared


def _label(item):
    if isinstance(item, hou.Node):
        return item.name()
    return f"a dot under {graph.source(item)[0].name()}"


def _overlaps(network, children):
    """Pairs of items whose wires run on top of each other. Two wires from one
    node read as one wire that splits, and two wires into one node (the fan
    into a Merge) read as wires that join, so they are not a pair."""
    pieces = []
    for item in children + list(network.networkDots()):
        for connection in item.inputConnections():
            source = connection.inputItem()
            if source is not None:
                line = drawing.wire_line([drawing.out_point(source, connection.outputIndex()),
                                          drawing.in_point(item, connection.inputIndex())], network)
                pieces.append((graph.source(source)[0], item, _runs(line)))
    return [(item, other) for (root, item, runs), (other_root, other, other_runs)
            in itertools.combinations(pieces, 2)
            if root != other_root and item != other and _on_top(runs, other_runs)]


def _runs(line):
    """The straight horizontal and vertical runs of a drawn line:
    (axis, level, low, high). Axis 0 is horizontal."""
    found = []
    for start, end in zip(line, line[1:]):
        for axis in (0, 1):
            across = 1 - axis
            if abs(end[across] - start[across]) < 1e-6 and abs(end[axis] - start[axis]) > 0.05:
                found.append((axis, start[across], *sorted((start[axis], end[axis]))))
    return found


def _on_top(runs, other_runs):
    """True when two lines share a stretch: the same direction, about the same
    level, and a common length. A long pair of parallel runs reads as one line
    from further apart."""
    for axis, level, low, high in runs:
        for other_axis, other_level, other_low, other_high in other_runs:
            common = min(high, other_high) - max(low, other_low)
            if axis == other_axis and common > 0.15 and \
                    abs(level - other_level) < (0.2 if common > 1.5 else 0.1):
                return True
    return False
