"""A script does not start a Houdini of its own: no rule holds the calls there.

Only a script of an agent is held. The handlers of the plugin start hython too.
"""
import os
import re
import subprocess

from . import house, overrides

REASON = "HYTHON_REASON"
# A program in command position: first, after a separator, or in quotes there.
PROGRAM = re.compile(
    r"(?:^|[\n;|&(]|(?:^|\s)(?:/c|/k|-c|-Command|start|call|exec|nohup|time|timeout\s+\S+)\s)\s*[\"']*"
    r"(?:[^\"'\n;|&]*[\\/])?(hython|hbatch|husk|hrender)(?:\d[\d.]*)?(?:\.exe|\.py)?(?=[\"'\s;|&)]|$)",
    re.IGNORECASE)


def problem(command, reason=None):
    """Why a script must not start `command`, or None."""
    if not house.on("no-bypass"):
        return None
    text = command if isinstance(command, (str, bytes)) else (
        subprocess.list2cmdline([os.fspath(part) for part in command])
        if isinstance(command, (list, tuple)) else os.fspath(command))
    text = os.fsdecode(text)
    found = PROGRAM.search(text)
    if found is None:
        return None
    if reason:
        overrides.write(command=text[:500], reason=reason)
        return None
    return (f"The script starts {found.group(1)}, which goes around the rules. Use session "
            f"action 'start' for another scene, render with background=true for a render, and "
            f"cook mode 'cache_write' for a cache. If none can do it, start it with subprocess and "
            f"{REASON}='<why>' in env: the reason is logged, and you tell the user.")


class Hold:
    """with Hold(refuse): <the script>. refuse(problem) raises."""

    def __init__(self, refuse):
        self.refuse = refuse

    def __enter__(self):
        self.popen = popen = subprocess.Popen.__init__
        self.system = system = os.system

        def held_popen(process, args, *rest, **named):
            # env is the eleventh argument of Popen.
            environment = named.get("env") or (rest[9] if len(rest) > 9 else None) or {}
            self.check(args, environment.get(REASON))
            return popen(process, args, *rest, **named)

        def held_system(command):
            self.check(command)
            return system(command)

        subprocess.Popen.__init__ = held_popen
        os.system = held_system
        return self

    def __exit__(self, *error):
        subprocess.Popen.__init__ = self.popen
        os.system = self.system
        return False

    def check(self, command, reason=None):
        found = problem(command, reason)
        if found:
            self.refuse(found)
