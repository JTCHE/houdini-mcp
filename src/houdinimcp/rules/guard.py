"""Hold the `hou` calls that a rule looks at, while one call of a tool runs.

Undo cannot take back a file or a long cook, so these calls are refused before
they run. A refusal is also kept here: a script that catches the exception
does not hide it, and the dispatch undoes what the call changed.
"""
# ponytail: a process that a script starts, a PDG cook and a ROP that reads a
# live simulation through LOPs are not held. Hold them when an agent uses them.
import re

import hou

from . import cache_version, licence, live_simulation, saved_networks, shown_simulation


class RuleBroken(Exception):
    """A rule refused a call. The text says what to do instead."""


def _save(guard, file_name=None, *rest, **named):
    path = file_name or hou.hipFile.path()
    return licence.save_problem(path) or saved_networks.problem(path)


def _merge(guard, file_name, *rest, **named):
    return licence.merge_problem(file_name)


def _press(guard, parm, *rest, **named):
    return cache_version.problem(parm.node(), parm.name())


def _render(guard, node, frame_range=(), *rest, **named):
    return cache_version.problem(node, "execute", frame_range)


def _cook(guard, node, force=False, frame_range=()):
    return guard.live(node, frame_range[1] if len(frame_range) > 1 else hou.frame())


def _geometry(guard, node, *rest, **named):
    return guard.live(node, hou.frame())


def _geometry_at_frame(guard, node, frame, *rest, **named):
    return guard.live(node, frame)


def _play(guard):
    return shown_simulation.problem_at(shown_simulation.shown_nodes(),
                                       hou.playbar.playbackRange()[1])


def _hscript(guard, command, *rest, **named):
    found = re.search(r"(?:^|[;\n])\s*(mwrite|render|opcook)\b", command)
    if found:
        return (f"HScript '{found.group(1)}' goes around the rules. Use scene_file to save, "
                f"render to render, and cook to cook.")
    return None


DOORS = [(hou.hipFile, name, _save) for name in ("save", "saveAndBackup",
                                                "saveAndIncrementFileName")] + [
    (hou.hipFile, "merge", _merge),
    (hou.Parm, "pressButton", _press),
    (hou.RopNode, "render", _render),
    (hou.OpNode, "cook", _cook),
    (hou.SopNode, "geometry", _geometry),
    (hou.SopNode, "geometryAtFrame", _geometry_at_frame),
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
            return original(*arguments, **named)
        return held

    def live(self, node, frame):
        """The problem of a live simulation, read once for a node and frame."""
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
