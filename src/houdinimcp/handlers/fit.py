"""Does a node fit the layout around it? Overlaps are in faults.problems;
these are the faults a person sees in a network that has no overlap: a node
off the column of its neighbours, a node beside the column of its chain, and
a node in a network box that the nodes it is wired to are not in."""
import hou

from . import drawing

ALIGNED = 0.15   # two nodes closer than this in x stand in one column


def problems(network, children, mine):
    """The fit faults of the nodes in `mine`."""
    faults = []
    positions = {node: tuple(node.position()) for node in children}
    for node in children:
        if node not in mine:
            continue
        if drawing.vertical(network):
            faults += _column_faults(node, positions)
        faults += _box_fault(node)
    return faults


def _column_faults(node, positions):
    x, y = positions[node]
    near = next((other for other, (other_x, other_y) in positions.items()
                 if ALIGNED < abs(other_x - x) < drawing.SLOT_X
                 and abs(other_y - y) < drawing.ROW_STEP * 2), None)
    if near is not None:
        offset = positions[near][0] - x
        return [f"{node.name()} is {abs(offset):.2f} {'left' if offset > 0 else 'right'} of "
                f"the column of {near.name()}: put it in that column, or a whole column "
                f"({drawing.COLUMN_STEP}) to the side"]
    source = node.input(0)
    if source is None or len(source.outputs()) > 1:
        return []      # a branch stands beside the column of its source
    for reader in node.outputs():
        if reader.input(0) == node and abs(reader.position()[0] -
                                           source.position()[0]) < ALIGNED \
                and abs(x - source.position()[0]) > ALIGNED:
            return [f"{node.name()} is outside the column of its input {source.name()} and "
                    f"its reader {reader.name()}: put it in their column"]
    return []


def _box_fault(node):
    frame = node.parentNetworkBox()
    if frame is None:
        return []
    neighbours = [other for other in list(node.inputs()) + list(node.outputs())
                  if isinstance(other, hou.Node) and other.parent() == node.parent()]
    if not neighbours or any(other.parentNetworkBox() == frame for other in neighbours):
        return []
    return [f"{node.name()} is in the box {frame.comment() or frame.name()!r}, but no node it "
            f"is wired to is: take it out of the box, or put it in the box of its inputs"]
