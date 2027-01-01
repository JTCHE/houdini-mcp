"""The faults of the network boxes of a network."""
import hou

from . import drawing
from ..rules import house


def problems(network, children, mine=None):
    """A box title that is a sentence or that the editor cuts off, a box in a
    box, two boxes that overlap, and a node inside a box it is not part of.
    With `mine`, only the boxes that hold or cover one of those nodes."""
    faults = []
    styled = house.on("clean-networks")
    frames = list(network.networkBoxes())
    shapes = {item: drawing.shape(item) for item in frames + children}
    members = {frame: {item for item in frame.items() if isinstance(item, hou.Node)}
               for frame in frames}
    relevant = [frame for frame in frames if mine is None or members[frame] & mine or any(
        node in mine and drawing.overlap(shapes[frame], shapes[node]) for node in children)]
    for frame in relevant:
        title = frame.comment()
        if styled and (len(title) > 24 or len(title.split()) > 3):
            faults.append(f"the box title {title[:40]!r} is a sentence: a title is one to three "
                          f"words, the text goes in a sticky note")
        elif len(title) * drawing.CHARACTER > drawing.size(frame)[0]:
            faults.append(f"the editor cuts off the box title {title!r}: the box is too narrow")
        outer = frame.parentNetworkBox()
        if styled and outer is not None:
            faults.append(f"the box {_title(frame)!r} sits inside the box {_title(outer)!r}: "
                          f"never put a box in a box")
        for other in frames:
            # Each pair once, named in one order, also when only one is relevant.
            if other != frame and (other.name() > frame.name() or other not in relevant) and \
                    other != outer and other.parentNetworkBox() != frame and \
                    drawing.overlap(shapes[frame], shapes[other]):
                first, second = sorted((frame, other), key=lambda one: one.name())
                faults.append(f"the boxes {_title(first)!r} and {_title(second)!r} overlap: a "
                              f"box never covers or holds another box")
        for node in children:
            if node not in members[frame] and drawing.overlap(shapes[frame], shapes[node]) and \
                    not any(node in members[other] and drawing.overlap(shapes[other], shapes[frame])
                            for other in frames if other != frame):
                faults.append(f"{node.name()} lies inside the box {_title(frame)!r} but is not "
                              f"part of it")
    return faults


def _title(frame):
    return frame.comment() or frame.name()
