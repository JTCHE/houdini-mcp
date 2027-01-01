"""Which nodes cook again on every frame, and why."""

import hou

from . import find, listing, timing


# Marks in the text of a parameter that make a node cook again every frame.
TIME_MARKS = ("$F", "$T", "$SF", "frame()", "time()", "$FF")

# Parameters that make a node time dependent by their value, not by an
# expression. A LOP Import set to "Animated" is the common one.
TIME_PARMS = ("timesample", "importtime", "sample_behavior", "timedependent",
              "cacheframe", "motionblur")


def _why_time_dependent(node):
    """The parameters and the inputs that make this node cook on every frame."""
    causes = []
    for parm in node.parms():
        expression = None
        try:
            expression = parm.expression()
        except hou.OperationFailed:
            pass
        raw = parm.rawValue()
        text = expression or (raw if isinstance(raw, str) else "")
        if any(mark in text for mark in TIME_MARKS):
            causes.append({"parm": parm.name(), "value": listing.shortened(text, 200)})
        elif parm.name() in TIME_PARMS and parm.eval():
            causes.append({"parm": parm.name(), "value": parm.eval()})
    upstream = []
    for other in node.inputs():
        try:
            if other is not None and other.isTimeDependent():
                upstream.append(other.path())
        except (AttributeError, hou.OperationFailed):
            continue
    return causes, upstream


def time_dependency(path, frames=None, limit=40):
    """Which nodes cook again on every frame, why they do, and what each costs.

    Playback is slow because of a small number of nodes. This names them, says
    what makes each one time dependent, and, with `frames`, times each one and
    sorts the answer by the time it takes. A node with no reason of its own
    takes it from an input, and the input is named.
    """
    node = find.node(path)
    dependent = []
    for child in [node] + list(node.allSubChildren()):
        try:
            if not child.isTimeDependent():
                continue
        except (AttributeError, hou.OperationFailed):
            continue
        causes, upstream = _why_time_dependent(child)
        dependent.append({"path": child.path(), "type": child.type().name(),
                          "time_dependent_parms": causes,
                          "time_dependent_inputs": upstream})

    report = {"path": path, "count": len(dependent)}
    if frames:
        # Time each one on its own: the sum over a chain says nothing about
        # which node in it is the slow one.
        for row in dependent[:limit]:
            target = hou.node(row["path"])
            if not target:
                continue
            timed = timing.cook_over([target], frames)
            row["mean_seconds"] = timed["mean_seconds"]
            row["total_seconds"] = timed["total_seconds"]
            if timed["errors"]:
                row["errors"] = timed["errors"]
        dependent.sort(key=lambda row: row.get("mean_seconds", 0), reverse=True)
        if len(dependent) > limit:
            report["not_timed"] = (f"{len(dependent) - limit} more nodes are time "
                                   f"dependent and were not timed. Raise limit, or "
                                   f"give a path deeper in the scene.")
    report["time_dependent"] = dependent
    return report
