"""A cache version on disk is never written over."""
import os

import hou

from ..handlers import cache

BUTTONS = cache.WRITE_BUTTONS + ("executebackground",)
# A picture or a preview is made again freely. A cache is not.
CACHE_PARMS = ("sopoutput", "file", "dopoutput", "lopoutput")


def writes_cache(node):
    # A USD render also has a lopoutput: the scene that it hands to husk.
    if node.parm("outputimage"):
        return False
    return cache.is_cache(node) and cache._output_parm(node).name() in CACHE_PARMS


def problem(node, button, frame_range=()):
    """Why `node` must not write now, or None."""
    if button not in BUTTONS or not writes_cache(node):
        return None
    output = cache._output_parm(node)
    frames = frames_of(node, frame_range)
    written = []
    for frame in frames:
        path = output.evalAtFrame(frame)
        if os.path.isfile(path):
            written.append(path)
    if not written:
        return None
    return (f"{node.path()} would write over {len(written)} of {len(frames)} frames that are "
            f"on disk ({written[0]}). Set the next version after the highest one on disk, then "
            f"write. To finish a run that stopped, use simmer with --allow-existing: it "
            f"writes only the missing frames.")


def frames_of(node, frame_range=()):
    """The frames that `node` writes, for this range or its own."""
    if len(frame_range) > 1:
        step = frame_range[2] if len(frame_range) > 2 else 1
        return _range(frame_range[0], frame_range[1], step)
    single = node.parm("trange")
    still = node.parm("timedependent")
    if (single and single.evalAsString() == "off") or (still and not still.eval()):
        return [hou.frame()]
    parms = [node.parm(name) for name in ("f1", "f2", "f3")]
    if not all(parms):
        return [hou.frame()]
    return _range(*(parm.eval() for parm in parms))


def _range(start, end, step):
    step = abs(step) or 1
    return [start + step * index for index in range(int((end - start) / step) + 1)]
