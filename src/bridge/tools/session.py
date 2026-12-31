"""session — which Houdini answers, and start, choose, stop or interrupt one."""
import json
import os

from mcp.types import ToolAnnotations

from ..connection import (HoudiniError, attach, call, describe, detach, forget_name, installs,
                          interrupt, live_sessions, of_the_user, start_gui, start_headless, start_hint,
                          status, stop_headless, stop_window)
from ..machine import gpu_memory


# stop and interrupt end work in a Houdini process.
ANNOTATIONS = ToolAnnotations(readOnlyHint=False, destructiveHint=True,
                              idempotentHint=False, openWorldHint=False)

PARAMS = {
    "action": 'One of "status", "list", "attach", "detach", "interrupt", "start", '
              '"start_gui", "stop".',
    "hip": "start and start_gui: the .hip file to open.",
    "port": "attach: the port of the Houdini to talk to, from list. interrupt: the "
            "Houdini to interrupt, when not the attached one.",
    "visible": "start_gui: show the window on the screen of the user. Only when the user asks "
               "for a window: it takes the focus.",
    "reason": "start and start_gui: who starts it and what it is for, in one line. The user "
              "reads it in list, and sees why a Houdini runs.",
    "discard_changes": "stop: close a window with changes that are not saved.",
    "version": 'start and start_gui: the Houdini release, for example "21.0" or '
               '"21.0.829".',
}


def tool(action: str = "status", hip: str = None, port: int = None,
         version: str = None, visible: bool = False, reason: str = None,
         discard_changes: bool = False) -> str:
    """Report the Houdini sessions, choose one, or start, stop or interrupt one.

    Use it first when a tool says that Houdini is not reachable, and use it to
    learn the Houdini version before you use an API that changed between
    releases.

    Several Houdini sessions can listen at the same time: the graphical one that
    holds the work of the user, and a headless one for your own tests. Every
    tool result names the session that answered, in `_session`. Read that line
    when a scene looks empty or wrong: an empty scene is usually the wrong
    session, not a lost scene.

    Do not use it to read the scene: scene_overview does that.

    When the user has the scene open in a window, build there: the user sees
    the work, and it goes in the scene that is open. A headless session is for
    a long cache, for a render, and for a file that no window has open.

    action:
        "status"    — the session that the bridge talks to now, the other
                      sessions, and the port. Starts nothing, and always
                      answers.
        "list"      — every Houdini that runs, with its version, its process
                      id, its .hip file, whether it has a window, whether it
                      answers, the GPU memory it holds, who started it and
                      why; and the Houdini versions installed.
        "attach"    — send every later command to the Houdini on `port`. Use it
                      when "list" shows more than one, and before you change
                      anything in a window of the user: without it the bridge
                      reads there and refuses every write. A start or an attach
                      that fails also leaves you with no attached session.
        "detach"    — forget the attached port and let the bridge choose again.
        "interrupt" — stop the call that runs now in the attached Houdini, or
                      in the one on `port`: a script past its budget, a loop
                      that will not end. Houdini answers again after it. A
                      single long cook does not return to Python; then, in a
                      Houdini with a window on Windows, it sends Escape to
                      the window, as the user would. A stopped simulation
                      keeps a partial cache.
        "start"     — start a headless Houdini (hython) and attach to it. It
                      loads the .hip file at `hip` when you give one. This is
                      the way to work on a file that is not open in a window:
                      the session stays, so one load serves every later call.
                      `version` chooses the release, for example "21.0" or
                      "21.0.829"; without it, the version of the Houdini window
                      that runs. A Houdini that already runs is not touched, so
                      this is the safe way to test while a person works.
        "start_gui" — start a Houdini with a real viewport, load `hip` in it
                      when you give one, and attach to it. `version` as for
                      "start". The user does not see it: on Windows it runs
                      on a hidden desktop, with the GPU, and ends with the
                      bridge. Use it for several captures or viewport tests;
                      one playblast needs no start, see capture. `visible`
                      shows the window on the screen of the user and leaves
                      it open: only when the user asks for a window.
        "stop"      — close the attached window when this bridge started it,
                      else stop the headless Houdini that this bridge started.
                      Do it as soon as the work ends: an open window holds
                      memory and a license. No other Houdini is touched.

    "start" and "start_gui" need `reason`.

    Returns JSON. The report says what to do next when nothing answers.
    """
    if action == "list":
        return json.dumps({"sessions": _with_gpu_memory(live_sessions()),
                           "installed": installs()},
                          separators=(",", ":"), default=str)

    # The action runs before anything reads the connection: the connection is
    # what these actions repair, so a broken one must not block them.
    done = None
    if action in ("start", "start_gui", "attach"):
        forget_name()
    if action in ("start", "start_gui") and not (reason or "").strip():
        raise HoudiniError(f"action '{action}' needs reason: who starts this Houdini and what "
                           f"it is for. The user reads it in the session list.")
    if action == "start":
        done = _load(hip, lambda: start_headless(version, reason) + _open_windows())
    elif action == "start_gui":
        done = _load(hip, lambda: start_gui(version, visible, reason))
    elif action == "attach":
        if not port:
            raise HoudiniError("action 'attach' needs a port. Call action='list' to see "
                               "the ports.")
        done = attach(port)
    elif action == "detach":
        done = detach()
    elif action == "interrupt":
        done = interrupt(port)
    elif action == "stop":
        done = stop_window(discard_changes) or stop_headless()
    elif action != "status":
        return (f"Unknown action '{action}'. Use 'status', 'list', 'attach', 'detach', "
                f"'interrupt', 'start', 'start_gui' or 'stop'.")

    houdini = None
    first = status()
    # After a stop the bridge has no session, and must not pick the user's window.
    if first["port_is_listening"] and action != "stop":
        try:
            houdini = call("session", {}, timeout=15)
        except HoudiniError as error:
            houdini = str(error)
    # Read after the call, so the report shows the connection that call made.
    report = status()
    _with_gpu_memory(report["sessions"])
    if done is not None:
        report["action"] = done
    if houdini is not None:
        report["houdini"] = houdini
    elif "problem" not in report and action != "stop":
        report["next_action"] = start_hint()
    return json.dumps(report, separators=(",", ":"), default=str)


def _load(hip, start):
    """Start a Houdini, and load `hip` in it when given. Not as an argument of
    the program: a load warning would then be a dialog."""
    if hip and not os.path.isfile(hip):
        raise HoudiniError(f"There is no file at {hip}.")
    done = start()
    if not hip:
        return done
    try:
        # A large scene takes minutes to load.
        loaded = call("scene_file", {"mode": "load", "path": hip, "discard_changes": True},
                      timeout=900, label="the load of hip")
    except HoudiniError as error:
        return f"{done} The load of {hip} reported: {error}"
    warnings = loaded.get("load_warnings")
    return f"{done} It loaded {hip}." + (f" Load warnings: {warnings}" if warnings else "")


def _open_windows():
    """A reminder of the windows that the user has open, at the moment when an
    agent starts to work somewhere else."""
    windows = [describe(entry) for entry in live_sessions()
               if entry.get("ui") and of_the_user(entry)]
    if not windows:
        return ""
    return (f" The user has a window open: {'; '.join(windows)}. Build in that scene there "
            f"(action='attach'), and use this session for caches and for other files.")


def _with_gpu_memory(sessions):
    """The sessions, each with the GPU memory that its process holds, in MB."""
    usage = gpu_memory.by_process()
    for entry in sessions:
        if entry.get("pid") in usage:
            entry["gpu_memory"] = usage[entry["pid"]]
    return sessions
