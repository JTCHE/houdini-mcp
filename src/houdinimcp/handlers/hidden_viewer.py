"""A movie of the real viewport from a Houdini that nobody sees.

An OpenGL ROP draws without a window, but not through the colour management of
the viewport: its fire clips to yellow and white. So another Houdini loads the
saved .hip file on a hidden desktop, makes the same capture call, and closes.
"""
import os
import socket
import time

import hou

from .. import protocol
from ..machine import hidden_desktop
from . import child

START_SECONDS = 240.0
CLOSE_SECONDS = 20.0


def needed():
    """True when this session must not, or cannot, draw the movie itself."""
    return hidden_desktop.AVAILABLE and \
        os.environ.get(protocol.WINDOW) != protocol.HIDDEN


def capture(arguments):
    """Make the capture call in a hidden Houdini. A generator: see server._step."""
    started = time.monotonic()
    hip, warning = child.saved_hip(allow_unsaved=True)
    environment = {key: value for key, value in os.environ.items()
                   if key not in ("HOUDINIMCP_PORT", "OFX_PLUGIN_PATH")}
    environment.update({
        protocol.WINDOW: protocol.HIDDEN, "HOUDINI_NO_START_PAGE_SPLASH": "1",
        protocol.REASON: f"draws one playblast for the Houdini with pid {os.getpid()}"})
    program = os.path.join(hou.getenv("HFS"), "bin", "houdini.exe")
    # Not with the file as an argument: a load warning would then be a dialog,
    # which nobody can close there.
    houdini = hidden_desktop.start([program], environment)
    connection = None
    try:
        yield START_SECONDS, lambda: _port(houdini) or houdini.poll() is not None
        port = _port(houdini)
        if not port:
            raise RuntimeError(f"The hidden Houdini that draws the movie did not answer "
                               f"within {START_SECONDS:.0f} seconds (exit code "
                               f"{houdini.poll()}). It may want a license, or the plugin is "
                               f"not installed: run houdinimcp-install.")
        connection = socket.create_connection((protocol.HOST, port), timeout=30)
        loaded = yield from _call(connection, "scene_file", {"mode": "load", "path": hip,
                                                                  "discard_changes": True})
        report = yield from _call(connection, "capture", arguments)
        connection.sendall(protocol.encode({"type": "execute", "params": {
            "source": "hou.ui.postEventCallback("
                      "lambda: hou.exit(suppress_save_prompt=True))"}}))
        yield CLOSE_SECONDS, lambda: houdini.poll() is not None
    finally:
        if connection is not None:
            connection.close()
        houdini.close()
        # A Houdini that is ended, not closed, leaves its session file.
        port = _port(houdini)
        if port:
            protocol.withdraw(port)
    report["viewer"] = (f"A hidden Houdini opened {hip}, drew the movie with its viewport and "
                        f"closed. Nothing showed on the screen.")
    report["seconds"] = round(time.monotonic() - started, 1)
    if warning:
        report.setdefault("warnings", []).append(warning)
    if loaded.get("load_warnings"):
        report.setdefault("warnings", []).append(loaded["load_warnings"])
    return report


def _call(connection, command, arguments):
    """Send one command and wait for its answer. The caller can interrupt the wait."""
    connection.settimeout(60)
    connection.sendall(protocol.encode({"type": command, "params": arguments}))
    connection.settimeout(0)
    while not _answered(connection):
        yield 1.0, lambda: _answered(connection)
    connection.settimeout(60)
    answer = protocol.receive(connection)
    if answer.get("status") != "success":
        raise RuntimeError(f"The hidden Houdini that draws the movie reported from {command}: "
                           f"{answer.get('message')}")
    return answer["result"]


def _port(houdini):
    """The port of the plugin in that process. Not protocol.sessions(): a
    forced port of this session hides the others there."""
    for name in os.listdir(protocol.SESSIONS_DIR):
        if name.endswith(".json"):
            entry = protocol.read_json(os.path.join(protocol.SESSIONS_DIR, name))
            if isinstance(entry, dict) and entry.get("pid") == houdini.pid:
                return entry["port"]
    return None


def _answered(connection):
    try:
        connection.recv(1, socket.MSG_PEEK)
    except BlockingIOError:
        return False
    return True
