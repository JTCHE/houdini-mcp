"""One module for each MCP tool, mirroring src/bridge/tools/.

A tool module holds:
    MUTATES        True when the tool can change the scene. The dispatch puts a
                   mutating call in one undo group, so no hand-kept list of
                   command names can drift from the code. A function of the
                   params when only some modes change the scene.
    run(**params)  the work. Plain JSON in, plain JSON out.
"""
import importlib
import inspect
import pkgutil

import hou

from ..handlers import changes, layout_watch
from ..rules import guard, live_simulation, playblasts, render_source, shown_simulation

MODULES = sorted(module.name for module in pkgutil.iter_modules(__path__))


def module_of(command: str):
    if command not in MODULES:
        raise ValueError(f"Unknown tool '{command}'. This plugin has: {', '.join(MODULES)}. "
                         f"The bridge and the plugin are different versions: run the "
                         f"installer again and restart Houdini.")
    return importlib.import_module(f"{__name__}.{command}")


def dispatch(command: str, params: dict, label: str = None):
    """Run one tool under the rules (see rules/). A call that breaks
    one changes nothing: what it did before the refusal is undone."""
    problem = (live_simulation.tool_problem(command, params)
               or render_source.tool_problem(command, params))
    if problem:
        raise guard.RuleBroken(problem)
    label = label or f"MCP: {command}"
    steps = len(hou.undos.undoLabels())
    shown = shown_simulation.Watch()
    result = None
    with guard.Guard() as held:
        try:
            result = _run(command, params, label)
            # A waiting call moves the frame in its later steps, and puts it back.
            problem = None if inspect.isgenerator(result) else shown.problem(command)
            if problem:
                guard.note(problem)
        except Exception:
            if not held.refusals:
                if shown.problem(command):
                    shown.restore_frame()
                raise
    if held.refusals:
        shown.restore_frame()
        # In the open group of a batch, the batch undoes its own steps.
        labels = hou.undos.undoLabels()
        undone = len(labels) > steps and labels[0] == label
        if undone:
            hou.undos.performUndo()
            held.refusals.insert(0, "Rolled back: no change that this call made to the "
                                    "scene is kept, because it broke a rule.")
        error = result.get("error") if isinstance(result, dict) else None
        if error and guard.RuleBroken.__name__ not in str(error):
            held.refusals.append(f"The call also failed by itself: {error}")
        printed = result.get("stdout") if isinstance(result, dict) else None
        if printed:
            held.refusals.append(f"It printed:\n{printed[-4000:]}")
        raise guard.RuleBroken(" ".join(held.refusals))
    request = playblasts.after_call()
    if request and isinstance(result, dict):
        result["playblast"] = request
    return result


def _run(command, params, label):
    """Run one tool. Wraps a mutating tool in one undo group, named `label`,
    and puts the layout faults that it caused first in its result."""
    module = module_of(command)
    mutates = getattr(module, "MUTATES", False)
    if mutates(params) if callable(mutates) else mutates:
        try:
            with hou.undos.group(label):
                with layout_watch.Watch() as watch:
                    result = module.run(**params)
                if inspect.isgenerator(result):
                    # A call that waits runs its steps after this group and this
                    # watch end, so neither covers it. The server must get the
                    # generator itself, not a result that wraps it.
                    # ponytail: no layout check for a waiting call; watch each step if a waiting call starts to add nodes.
                    return result
                return watch.finish(result)
        finally:
            # What this call changed is not a change of the user.
            changes.refresh()
    return module.run(**params)


def as_list(value):
    """One item or a list of items, always as a list."""
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


class Arguments(dict):
    """The arguments of one item. A missing one names itself and the mode,
    because a bare KeyError says nothing about what the call lacks."""

    def __init__(self, mode, values):
        super().__init__(values)
        self.mode = mode
        self.read = {"mode"}

    def __missing__(self, key):
        raise ValueError(f"mode '{self.mode}' needs the argument '{key}'.")

    def __getitem__(self, key):
        self.read.add(key)
        return super().__getitem__(key)

    def get(self, key, default=None):
        self.read.add(key)
        return super().get(key, default)

    def __contains__(self, key):
        self.read.add(key)
        return super().__contains__(key)

    def unread(self):
        """The arguments that the mode did not look at. A call that gives one
        expects an effect that did not happen."""
        return sorted(key for key in self.keys() if key not in self.read)


def items_of(mode, items, defaults):
    """One item or a list of them, each merged over the defaults. An item can
    carry its own `mode`; the mode of the call is the default."""
    return ([Arguments(item.get("mode", mode), {**defaults, **item}) for item in as_list(items)]
            or [Arguments(mode, defaults)])


def run_items(mode, items, defaults, one):
    """Run one(mode, arguments) for each item. A failed item keeps its error,
    and an argument that the mode did not read is reported, not ignored."""
    results = []
    for arguments in items_of(mode, items, defaults):
        try:
            result = one(arguments.mode, arguments)
        except Exception as error:
            result = {"error": f"{type(error).__name__}: {error}", "item": dict(arguments)}
        unread = arguments.unread()
        if unread and isinstance(result, dict) and "error" not in result:
            result["ignored_arguments"] = (
                f"mode '{arguments.mode}' does not read {', '.join(unread)}; "
                f"they had no effect.")
        results.append(result)
    return results[0] if len(results) == 1 else {"count": len(results), "results": results}


def unknown_mode(mode):
    """The bridge refuses a mode that it does not know, so a mode that arrives
    here is one that this plugin lacks."""
    return ValueError(f"This plugin has no mode '{mode}'. The bridge and the plugin are different "
                      f"versions: run the installer again and restart Houdini.")
