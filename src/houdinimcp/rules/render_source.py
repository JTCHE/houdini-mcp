"""A render reads a cache, not a live simulation. A node that writes a cache is
the exception: to cook the simulation is its job.
"""
import hou

from . import cache_version, live_simulation


def owner(node):
    """The node that the user sees: the asset around a node inside a locked one."""
    while node.isInsideLockedHDA():
        node = node.parent()
    return node


def starts_write(pressed):
    """True when a press of this parameter, or a render of this node, writes a cache."""
    if isinstance(pressed, hou.Parm):
        return pressed.name() in cache_version.BUTTONS and \
            cache_version.writes_cache(owner(pressed.node()))
    return cache_version.writes_cache(owner(pressed))


def problem(node, button, frame_range=()):
    """Why `node` must not write now, or None."""
    if button not in cache_version.BUTTONS:
        return None
    node = owner(node)
    if cache_version.writes_cache(node):
        return cache_version.problem(node, button, frame_range)
    if not isinstance(node, (hou.RopNode, hou.LopNode, hou.TopNode)):
        return None
    return live_simulation.problem(node, max(cache_version.frames_of(node, frame_range)))


def tool_problem(command, params):
    """The same rule for a render that a separate process starts."""
    if command != "render" or params.get("mode", "start") != "start":
        return None
    node = hou.node(params.get("path") or "")
    return problem(node, "execute", params.get("frame_range") or ()) if node else None
