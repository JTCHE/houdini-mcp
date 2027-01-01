"""Hold the `hou` calls that a rule looks at, while one call of a tool runs.

Undo cannot take back a file or a long cook, so these calls are refused before
they run. A refusal is also kept here: a script that catches the exception
does not hide it, and the dispatch undoes what the call changed.
"""
import re

import hou

from . import (house, licence, live_simulation, playblasts, render_source, saved_networks,
               shown_simulation, task_cook)


class RuleBroken(Exception):
    """A rule refused a call. The text says what to do instead."""


def _save(guard, file_name=None, *rest, **named):
    path = file_name or hou.hipFile.path()
    return licence.save_problem(path) or saved_networks.problem(path)


def _merge(guard, file_name, *rest, **named):
    return licence.merge_problem(file_name)


def _press(guard, parm, *rest, **named):
    if guard.writes:
        return None
    if parm.name() == "cookbutton" and isinstance(parm.node(), hou.OpNode):
        return task_cook.problem(parm.node())
    return render_source.problem(parm.node(), parm.name())


def _render(guard, node, frame_range=(), *rest, **named):
    if guard.writes:
        return None
    return render_source.problem(node, "execute", frame_range)


def _keep_written(written, frame_range=(), *rest, **named):
    if isinstance(written, hou.Parm):
        playblasts.wrote(render_source.owner(written.node()),
                         background=written.name() == "executebackground")
    else:
        playblasts.wrote(render_source.owner(written), frame_range)


def _cook(guard, node, force=False, frame_range=()):
    return guard.live(node, frame_range[1] if len(frame_range) > 1 else hou.frame())


def _geometry(guard, node, *rest, **named):
    return guard.live(node, hou.frame())


def _geometry_at_frame(guard, node, frame, *rest, **named):
    return guard.live(node, frame)


def _stage(guard, node, *rest, **named):
    frame = named.get("frame")
    return guard.live(node, hou.frame() if frame is None else frame)


def _tasks(guard, node, *rest, **named):
    return task_cook.problem(node, named.get("nodes") or ())


def _output_tasks(guard, node, *rest, **named):
    return task_cook.problem(node, outputs=True)


def _play(guard):
    return shown_simulation.problem_at(shown_simulation.shown_nodes(),
                                       hou.playbar.playbackRange()[1])


def _hscript(guard, command, *rest, **named):
    found = re.search(r"(?:^|[;\n])\s*(mwrite|render|opcook)\b", command)
    if not found:
        return None
    if not house.on("no-bypass"):
        return licence.save_problem(hou.hipFile.path()) if found.group(1) == "mwrite" else None
    return (f"HScript '{found.group(1)}' goes around the rules. Use scene_file to save, "
            f"render to render, and cook to cook.")


DOORS = [(hou.hipFile, name, _save) for name in ("save", "saveAndBackup",
                                                "saveAndIncrementFileName")] + [
    (hou.hipFile, "merge", _merge),
    (hou.Parm, "pressButton", _press),
    (hou.RopNode, "render", _render),
    (hou.OpNode, "cook", _cook),
    (hou.SopNode, "geometry", _geometry),
    (hou.SopNode, "geometryAtFrame", _geometry_at_frame),
    (hou.LopNode, "stage", _stage),
    (hou.TopNode, "cookWorkItems", _tasks),
    (hou.TopNode, "executeGraph", _tasks),
    (hou.TopNode, "cookOutputWorkItems", _output_tasks),
    (hou.TopNode, "cookAllOutputWorkItems", _output_tasks),
    (hou.playbar, "play", _play),
    (hou.playbar, "reverse", _play),
    (hou, "hscript", _hscript),
]

_running = []


class Guard:
    """with Guard() as guard: <the call>, then read guard.refusals."""

    def __enter__(self):
        self.refusals = []
        self.seen = {}
        self.saved = []
        self.checking = False
        # The cache writes that passed and run now. A File Cache presses the
        # button of a ROP inside it, and cooks its source.
        self.writes = []
        if _running:
            return _running[0]
        _running.append(self)
        for owner, name, check in DOORS:
            own = vars(owner).get(name)
            original = getattr(owner, name)
            self.saved.append((owner, name, own))
            setattr(owner, name, self._held(original, check))
        return self

    def __exit__(self, *error):
        for owner, name, own in self.saved:
            if own is None:
                delattr(owner, name)
            else:
                setattr(owner, name, own)
        if self in _running:
            _running.remove(self)
        return False

    def _held(self, original, check):
        def held(*arguments, **named):
            if not self.checking:
                # The check itself reads the scene through the same calls.
                self.checking = True
                try:
                    problem = check(self, *arguments, **named)
                finally:
                    self.checking = False
                if problem:
                    refuse(problem)
            writes = check in (_press, _render) and not self.writes and \
                render_source.starts_write(*arguments[:1])
            if not writes:
                return original(*arguments, **named)
            self.writes.append(True)
            try:
                result = original(*arguments, **named)
            finally:
                self.writes.clear()
            _keep_written(*arguments, **named)
            return result
        return held

    def live(self, node, frame):
        """The problem of a live simulation, read once for a node and frame."""
        if self.writes:
            return None
        key = (node.sessionId(), frame)
        if key not in self.seen:
            self.seen[key] = live_simulation.problem(node, frame)
        return self.seen[key]


def note(problem):
    """Keep a broken rule that is found after the change was made."""
    if _running and problem not in _running[0].refusals:
        _running[0].refusals.append(problem)


def refuse(problem):
    note(problem)
    raise RuleBroken(problem)
