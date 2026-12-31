"""A PDG cook meets the rules of the ROPs that its tasks run.

The tasks run in other processes, so they are read before the cook starts.
"""
# ponytail: a frame that a wedge or an upstream work item sets, and the .hip of
# another scene, are not read. Read the work items when an agent uses them.
import hou

from . import cache_version, live_simulation

WRITE_FILES = "2"
RANGES = ("1", "2")
ROP_RANGE = "3"


def problem(node, requested=(), outputs=False):
    """Why the TOP network or node must not cook, or None."""
    for task in _upstream(list(requested) or _roots(node, outputs)):
        rop = _rop(task)
        if rop is None:
            continue
        frame_range = _frame_range(task, rop)
        if cache_version.writes_cache(rop):
            # The other cache modes keep the frames that are on disk.
            mode = task.parm("pdg_cachemode")
            found = mode and mode.evalAsString() == WRITE_FILES and cache_version.problem(
                rop, "execute", frame_range)
        else:
            found = live_simulation.problem(rop, frame_range[1])
        if found:
            return f"{task.path()} is a task of this cook. {found}"
    return None


def _roots(node, outputs):
    if node.childTypeCategory() != hou.topNodeTypeCategory() or not node.children():
        return [node]
    ends = [child for child in node.children() if child.type().name() == "output"] if outputs else []
    return ends + [one for one in [node.displayNode()] if one is not None]


def _upstream(roots):
    queue = list(roots)
    for one in queue:
        queue += [source for source in one.inputs() if source is not None and source not in queue]
    return [one for one in queue if isinstance(one, hou.TopNode) and not one.isBypassed()]


def _rop(task):
    """The node that a task renders: a fetched one, or the task itself."""
    path = task.parm("roppath")
    if path:
        return task.node(path.evalAsString())
    return task if task.parm("framegeneration") else None


def _frame_range(task, rop):
    generation = task.parm("framegeneration")
    choice = generation.evalAsString() if generation else ""
    if choice == ROP_RANGE:
        frames = cache_version.frames_of(rop)
        return frames[0], frames[-1], 1
    names = ("range1", "range2", "range3") if task.parm("range1") else ("f1", "f2", "f3")
    if choice in RANGES and all(task.parm(name) for name in names):
        return tuple(task.parm(name).eval() for name in names)
    return hou.frame(), hou.frame(), 1
