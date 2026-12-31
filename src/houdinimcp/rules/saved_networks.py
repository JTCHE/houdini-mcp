"""A saved network is one that a person can read: it ends in OUT_, and its
layout has no fault that the agent made.

The check runs at a save and not before, because a network that is half built
breaks it always. It reads only the networks that calls changed since the last
save, so an old network of the user does not stop a save. The agent can save
with a reason; the reason goes to a log that the user reads.
"""
import json
import os
import time

import hou

from .. import protocol
from ..handlers import layout

# network path -> its layout faults before the first change since the last save
_touched = {}
_reason = []


def touch(path, faults):
    _touched.setdefault(path, set(faults))


def clear():
    _touched.clear()


def log_file():
    return os.path.join(protocol.data_dir(), "rule_overrides.jsonl")


class because:
    """with because(reason): a save in here passes, and the reason is logged."""

    def __init__(self, reason):
        self.reason = (reason or "").strip()

    def __enter__(self):
        if self.reason:
            _reason.append(self.reason)
        return self

    def __exit__(self, *error):
        _reason.clear()
        return False


def problem(path):
    """Why the scene must not be saved to `path` yet, or None."""
    found = faults()
    if not found:
        return None
    if _reason:
        os.makedirs(protocol.data_dir(), exist_ok=True)
        with open(log_file(), "a", encoding="utf-8") as handle:
            handle.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"),
                                     "scene": path, "reason": _reason[-1],
                                     "faults": found}, ensure_ascii=False) + "\n")
        return None
    return (f"The scene is not saved. Networks that you changed have faults: "
            f"{json.dumps(found, ensure_ascii=False)}. Fix them and save again. If a fault must "
            f"stay, use scene_file with override_reason, and tell the user the reason.")


def faults():
    """{network path: its faults} for the networks changed since the last save."""
    found = {}
    for path, before in _touched.items():
        network = hou.node(path)
        if network is None:
            continue
        lines = [line for line in layout.problems(network) if line not in before]
        missing = _no_output(network)
        if missing:
            lines.append(missing)
        if lines:
            found[path] = lines
    return found


def _no_output(network):
    if network.childTypeCategory() != hou.sopNodeTypeCategory() or len(network.children()) < 2:
        return None
    outputs = [child.name() for child in network.children() if child.type().name() == "output"]
    if any(name.startswith("OUT_") for name in outputs):
        return None
    if outputs:
        return f"Rename the Output node {outputs[0]} to OUT_{network.name().upper()}."
    return f"End the network in an Output node named OUT_{network.name().upper()}."
