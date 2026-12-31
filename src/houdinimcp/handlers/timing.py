"""Time: run work at other frames, and measure how long a cook takes.

Every tool that reads or cooks at a frame other than the current one comes
through here, so no tool leaves the user on a frame that they did not choose.
"""
import time

import hou

from .geometry import failure


def frame_list(frames, default=None):
    """The frames a caller asked for, as a list of numbers.

    Accepts one number, a list of numbers, or [start, end, step] written as
    {"start": s, "end": e, "step": n}. A range with no step uses 1.
    """
    if frames is None:
        return list(default or [])
    if isinstance(frames, (int, float)):
        return [float(frames)]
    if isinstance(frames, dict):
        start = float(frames["start"])
        end = float(frames.get("end", start))
        step = float(frames.get("step", 1)) or 1.0
        count = int(abs(end - start) / abs(step)) + 1
        return [start + step * index for index in range(count)]
    return [float(frame) for frame in frames]


class keep_frame:
    """Put the playbar back where the user had it, whatever happens."""

    def __enter__(self):
        self.frame = hou.frame()
        return self

    def __exit__(self, *error):
        if hou.frame() != self.frame:
            hou.setFrame(self.frame)
        return False


def at_frames(frames, work, default=None):
    """Run `work()` at each frame and return one result for each.

    `work` takes no argument: the caller closes over what it needs. The playbar
    goes back to the frame it was on, so a read never moves the user in time.
    """
    wanted = frame_list(frames, default)
    if not wanted:
        return work()
    results = []
    with keep_frame():
        for frame in wanted:
            hou.setFrame(frame)
            results.append({"frame": frame, "result": work()})
    return {"frames": wanted, "results": results}


def cook_over(nodes, frames, force=True):
    """Cook nodes over a list of frames and report the time of each frame.

    The time for each frame is the number that decides a look: it says whether
    a resolution is usable. It costs nothing to measure, and an agent that does
    not get it writes the same loop in `execute` again and again.
    """
    wanted = frame_list(frames, [hou.frame()])
    seconds, rows = [], []
    errors, warnings = [], []
    failed = {}
    with keep_frame():
        for frame in wanted:
            hou.setFrame(frame)
            started = time.time()
            for node in nodes:
                try:
                    node.cook(force=force)
                except hou.OperationFailed as error:
                    record = failed.setdefault(node.path(), {
                        "path": node.path(), "message": str(error).strip(),
                        "nodes_with_errors": failure(node), "frames": []})
                    record["frames"].append(frame)
            seconds.append(round(time.time() - started, 3))
            # Counts and bounds at each frame answer most "does it move, does it
            # grow" questions without a script that cooks and prints.
            shapes = [_shape(node) for node in nodes if node.path() not in failed]
            rows += [[frame, seconds[-1], *shape] for shape in shapes if shape] or [
                [frame, seconds[-1]]]
            for node in nodes:
                errors += [f"{node.path()}: {line}" for line in node.errors()]
                warnings += [f"{node.path()}: {line}" for line in node.warnings()]
    slowest = max(range(len(seconds)), key=seconds.__getitem__)
    columns = ["frame", "seconds", "path", "points", "prims", "bounds_min", "bounds_max"]
    if len(nodes) == 1:
        # The call names the only node, so no row repeats it.
        columns.remove("path")
        rows = [row[:2] + row[3:] for row in rows]
    columns = columns[:max(map(len, rows))]
    return {
        "ok": not failed and not errors,
        "failed": list(failed.values()),
        "frames": len(seconds),
        "total_seconds": round(sum(seconds), 3),
        "mean_seconds": round(sum(seconds) / len(seconds), 3),
        "slowest_frame": wanted[slowest],
        "slowest_seconds": seconds[slowest],
        "per_frame": {"columns": columns, "rows": rows},
        # A cook error gives an empty result and no exception, so it belongs
        # in every answer that cooked something.
        "errors": sorted(set(errors)),
        "warnings": sorted(set(warnings)),
    }


def _shape(node):
    """[path, points, prims, low corner, high corner] of what a SOP cooked, or None."""
    geometry = node.geometry() if isinstance(node, hou.SopNode) else None
    if geometry is None:
        return None
    box = geometry.boundingBox()
    corners = [[round(value, 3) for value in corner] for corner in
               (box.minvec(), box.maxvec())] if box.isValid() else [None, None]
    return [node.path(), geometry.intrinsicValue("pointcount"),
            geometry.intrinsicValue("primitivecount"), *corners]


def after_parm(edit, nodes):
    """The recook that one parameter edit causes: cook `nodes`, set the
    parameter, then time the cook of each node that the edit made dirty,
    inputs first, so each time is the node's own. The edit is undone after.

    `edit` is {"parm": "/obj/geo1/sphere1/rad", "value": 2}; a parameter
    tuple takes a list.
    """
    if not isinstance(edit, dict) or "parm" not in edit or "value" not in edit:
        raise ValueError('after_parm needs {"parm": "/path/to/node/parm", "value": ...}.')
    target = hou.parm(edit["parm"]) or hou.parmTuple(edit["parm"])
    if target is None:
        raise ValueError(f"after_parm: no parameter at {edit['parm']}.")
    if not hou.undos.areEnabled():
        raise ValueError("after_parm needs undo, and undo is off in this session: the "
                         "edit could not be taken back.")
    # The nodes inside a locked asset and VOP nodes cook as part of their
    # parent, so only the parent has a time of its own.
    order = sorted((node for node in nodes if not node.isInsideLockedHDA()
                    and not isinstance(node, hou.VopNode)),
                   key=lambda node: len(node.inputAncestors()))
    for node in order:
        _cook_quietly(node)
    before = {node.path(): node.cookCount() for node in order}
    with hou.undos.group("MCP: after_parm"):
        target.set(edit["value"])
    rows = []
    try:
        for node in order:
            started = time.perf_counter()
            _cook_quietly(node)
            seconds = time.perf_counter() - started
            if node.cookCount() > before[node.path()]:
                rows.append({"path": node.path(), "type": node.type().name(),
                             "seconds": round(seconds, 4)})
    finally:
        try:
            hou.undos.performUndo()
        except hou.Error as error:
            # Inside batch: the batch rolls back its group, and this edit in it.
            raise ValueError("after_parm takes its edit back with undo, and Houdini cannot "
                             "undo inside an open undo group, as in batch. Call the tool "
                             "on its own.") from error
    rows.sort(key=lambda row: -row["seconds"])
    return {"parm": edit["parm"], "value": edit["value"], "undone": True,
            "recooked": len(rows), "not_recooked": len(order) - len(rows),
            "total_seconds": round(sum(row["seconds"] for row in rows), 4), "nodes": rows,
            "note": "The cook after the edit, by node, slowest first. A node the edit "
                    "did not make dirty is not listed."}


def _cook_quietly(node):
    # A node that fails still cost its time; its error shows in the other reads.
    try:
        node.cook()
    except hou.OperationFailed:
        pass
