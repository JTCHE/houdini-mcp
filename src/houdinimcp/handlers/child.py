"""A separate hython that opens the saved .hip file and runs one handler
function there. The session stays free, and the child never saves, so the
.hip file keeps nothing that the function makes."""
import json
import os
import subprocess
import sys
import time

import hou

from .. import protocol

# The child prints its result on one line after this mark.
RESULT_MARK = "MCP result: "

SCRIPT = r'''
import importlib, inspect, json, sys, hou
args = json.loads(sys.argv[1])
sys.path.insert(0, args["plugin"])
hou.hipFile.load(args["hip"], suppress_save_prompt=True, ignore_load_warnings=True)
module = importlib.import_module("houdinimcp.handlers." + args["module"])
result = getattr(module, args["function"])(**args["arguments"])
if inspect.isgenerator(result):
    try:
        while True:
            next(result)
    except StopIteration as stop:
        result = stop.value
print(args["mark"] + json.dumps(result, default=str), flush=True)
'''


def saved_hip(allow_unsaved):
    """The .hip file on disk, and a warning when the session has changes that
    are not in it. Without `allow_unsaved`, such changes are an error."""
    hip = hou.hipFile.path()
    if not os.path.isfile(hip):
        raise ValueError("A separate hython opens the .hip file on disk, and this scene is not "
                         "saved. Save first (scene_file mode 'save', when the user agrees).")
    if not hou.hipFile.hasUnsavedChanges():
        return hip, None
    if not allow_unsaved:
        raise ValueError("A background render opens the .hip file on disk, and this session "
                         "has changes that are not in it. Save first (scene_file mode "
                         "'save', when the user agrees), or render in the session.")
    if not hou.isUIAvailable():
        # hython reports unsaved changes after every load and save.
        return hip, f"The separate Houdini reads {hip} as it is on disk."
    return hip, (f"This session has changes that are not saved. The separate Houdini reads "
                 f"{hip} as it is on disk, without them.")


def start(module, function, arguments, label, hip):
    """Start the child and return (process, log path)."""
    hython = os.path.join(hou.getenv("HFS"), "bin",
                          "hython.exe" if sys.platform == "win32" else "hython")
    folder = os.path.join(protocol.data_dir(), "renders")
    os.makedirs(folder, exist_ok=True)
    log = os.path.join(folder, f"{label}_{time.strftime('%Y%m%d_%H%M%S')}.log")
    plugin = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    args = {"hip": hip, "plugin": plugin, "module": module, "function": function,
            "arguments": arguments, "mark": RESULT_MARK}
    detach = ({"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
              if sys.platform == "win32" else {"start_new_session": True})
    with open(log, "w") as handle:
        process = subprocess.Popen([hython, "-c", SCRIPT, json.dumps(args)],
                                   stdout=handle, stderr=subprocess.STDOUT,
                                   stdin=subprocess.DEVNULL, **detach)
    return process, log


def result(process, log):
    """A generator that waits for the child to end and returns its result."""
    while process.poll() is None:
        yield 2.0, lambda: process.poll() is not None
    with open(log, errors="replace") as handle:
        text = handle.read()
    for line in reversed(text.splitlines()):
        if line.startswith(RESULT_MARK):
            return json.loads(line[len(RESULT_MARK):])
    raise RuntimeError(f"The separate hython ended with code {process.returncode} and no "
                       f"result. The end of its log {log}:\n{text.strip()[-1500:]}")
