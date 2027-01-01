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
    "hip": "start, start_gui: the .hip file to open.",
    "port": "attach: the port of the Houdini, from list. interrupt: the Houdini to interrupt, "
            "when not the attached one.",
    "visible": "start_gui: show the window, which then stays open. Only when the user asks for "
               "a window: it takes the focus.",
    "reason": "start, start_gui: needed. Who starts it and what for, in one line for the user.",
    "discard_changes": "stop: close a window with changes that are not saved.",
    "version": 'start, start_gui: the release, for example "21.0" or "21.0.829". Without it, '
               "the version of the window that runs.",
}


def tool(action: str = "status", hip: str = None, port: int = None,
         version: str = None, visible: bool = False, reason: str = None,
         discard_changes: bool = False) -> str:
    """Report the Houdini sessions, choose one, or start, stop or interrupt one.

    Several can run at once. Each tool result names the one that answered, in
    `_session`: an empty scene is usually the wrong session, not a lost scene.
    Build in the window that has the scene open: the user sees the work. Use a
    headless session for a long cache, a render, and a file that no window has
    open.

    action:
      "status" — the attached session and the others. Starts nothing.
      "list" — every Houdini that runs, who started it and why, its file, its GPU
          memory; and the Houdini versions installed.
      "attach" — send every later call to the Houdini on `port`. Without it, the
          bridge only reads in a window of the user and refuses each write.
      "detach" — let the bridge choose again.
      "interrupt" — stop the call that runs now. A stopped simulation keeps a
          partial cache.
      "start" — start a headless Houdini and attach to it. It stays, so one load
          of `hip` serves every later call.
      "start_gui" — the same with a real viewport, on a hidden desktop, for several
          captures or viewport tests. It ends with the bridge.
      "stop" — close the session that this bridge started. Do it as soon as the
          work ends: it holds memory and a license.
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
