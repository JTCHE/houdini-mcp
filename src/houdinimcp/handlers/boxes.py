"""Put a node in the network box it belongs to. The editor draws a box over
every item that is not a member, so a node that lies in the area of a box but
is not in it draws behind the box, while its position looks right."""
import hou

from . import drawing

MARGIN = 0.3   # room between a node and the edge of the box that grows to hold it


def adopt(node, new):
    """Add `node`, a node or a dot, to the box whose area it lies in. A `new`
    node outside every box goes in the box of its inputs, which grows to hold
    it, unless the box would then cover another box or a node that is not in
    it. Returns a line that says what happened, or None when nothing did."""
    if node.parentNetworkBox() is not None:
        return None
    frames = list(node.parent().networkBoxes())
    if not frames:
        return None
    shape = drawing.shape(node)
    covering = [frame for frame in frames if drawing.overlap(shape, drawing.shape(frame))]
    if covering:
        frame = min(covering, key=_area)
    elif new and isinstance(node, hou.Node):
        sources = [connection.inputItem() for connection in node.inputConnections()]
        frame = next((source.parentNetworkBox() for source in sources
                      if source is not None and source.parentNetworkBox() is not None), None)
        if frame is None:
            return f"{node.name()} is in no network box: neither its place nor its inputs are"
    else:
        return None
    left, bottom, right, top = drawing.shape(frame)
    grown = [min(left, shape[0] - MARGIN), min(bottom, shape[1] - MARGIN),
             max(right, shape[2] + MARGIN), max(top, shape[3] + MARGIN)]
    if not covering:
        blocker = next((other for other in list(node.parent().children()) + frames
                        if other not in (node, frame) and other.parentNetworkBox() != frame
                        and drawing.overlap(grown, drawing.shape(other))), None)
        if blocker is not None:
            return (f"{node.name()} is in no network box: the box of its inputs "
                    f"{_title(frame)!r} would cover {blocker.name()} if it grew to hold it")
    frame.addItem(node)
    frame.setBounds(hou.BoundingRect(*grown))
    if isinstance(node, hou.NetworkDot):
        return None   # a dot has no name to report; its wire is the node's
    return f"{node.name()} went into the box {_title(frame)!r}"


def _area(frame):
    width, height = frame.size()
    return width * height


def _title(frame):
    return frame.comment() or frame.name()
