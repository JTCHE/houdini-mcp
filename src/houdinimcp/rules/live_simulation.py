"""A simulation is cooked into a File Cache, not live.

A live cook is lost on the next change. The first frames are free, because a
test of the source and of the price of a frame needs them.
"""
import hou

from ..handlers import dops, timing
from . import cache_version, house

FREE_FRAMES = 24

PATHS = (hou.stringParmType.NodeReference, hou.stringParmType.NodeReferenceList)
# LOP assets that hold a SOP network of the user.
EDITABLE = {"sopcreate": "sopnet/create", "sopmodify": "modify/modify"}

# A simulation inside an asset is found once for each node type.
_solver_types = {}


def problem(node, frame):
    """Why `node` must not cook at `frame`, or None."""
    if not house.on("cache-simulations"):
        return None
    # Most calls end here, with no walk of the network.
    if frame - hou.playbar.frameRange()[0] < FREE_FRAMES and frame >= hou.playbar.frameRange()[0]:
        return None
    solver = live_solver(node)
    if solver is None:
        return None
    start = dops._start_frame(solver)
    if frame - start < FREE_FRAMES:
        return None
    place = "after it" if solver == node else f"between it and {node.path()}"
    return (f"{solver.path()} is a simulation with no File Cache {place}, and "
            f"frame {frame:g} is {frame - start:g} frames after its start. "
            f"A live cook is free for {FREE_FRAMES} frames. For more, put a File Cache after "
            f"the solver, write it (cook mode 'cache_write'), and read that.")


def live_solver(node):
    """The nearest solver that `node` cooks live, or None."""
    queue = [node]
    seen = {node.path()}
    for one in queue:
        if _reads_from_disk(one) or (one is not node and _writes_first(one)):
            continue
        if is_solver(one) and not _bypassed(one):
            return one
        for source in list(one.inputs()) + _named(one) + _inside(one):
            if source is not None and source.path() not in seen:
                seen.add(source.path())
                queue.append(source)
    return None


def _writes_first(node):
    """A ROP before another one: it writes its cache, then the next one runs."""
    return isinstance(node, hou.RopNode) and cache_version.writes_cache(node)


def _named(node):
    """The nodes that the path parameters of `node` name. A channel reference
    reads a number and cooks nothing."""
    if not node.references(include_children=False):
        return []
    found = []
    for parm in node.parms():
        template = parm.parmTemplate()
        if (template.type() != hou.parmTemplateType.String or not parm.rawValue()
                or template.stringType() not in PATHS or parm.name().startswith("exclude")):
            continue
        if template.stringType() == hou.stringParmType.NodeReference:
            found.append(node.node(parm.evalAsString()))
        else:
            # A list names what a renderer or an import may draw.
            found += [one for one in parm.evalAsNodes()
                      if not isinstance(one, hou.ObjNode) or one.isObjectDisplayed()
                      or parm.name().startswith("force")]
    return found


def _inside(node):
    """The SOP that a network gives to the node that reads it."""
    network = node.node(EDITABLE.get(node.type().nameComponents()[2], "."))
    if (network is None or network.isLockedHDA()
            or network.childTypeCategory() != hou.sopNodeTypeCategory()):
        return []
    return [network.displayNode()]


def is_solver(node):
    if not isinstance(node, (hou.SopNode, hou.DopNode)) or node.isInsideLockedHDA():
        return False
    name = node.type().name()
    if name not in _solver_types:
        _solver_types[name] = "solver" in node.type().nameComponents()[2].lower() or any(
            one.childTypeCategory() == hou.dopNodeTypeCategory()
            for one in [node] + (list(node.allSubChildren()) if node.isLockedHDA() else []))
    return _solver_types[name]


def _bypassed(node):
    return hasattr(node, "isBypassed") and node.isBypassed()


def _reads_from_disk(node):
    toggle = node.parm("loadfromdisk")
    return toggle is not None and bool(toggle.eval()) and not _bypassed(node)


def tool_problem(command, params):
    """The same rule for a call that draws a node outside the held calls: a
    capture and a playblast cook in a viewer or in another process."""
    if command == "capture" and params.get("mode") != "network":
        path = params.get("node")
        if not path and (params.get("mode") == "flipbook" or params.get("frames") is not None
                         or params.get("frame_range")):
            # With no node it draws what the viewers show, over the frames.
            from . import shown_simulation
            return shown_simulation.problem_at(shown_simulation.shown_nodes(),
                                               _last_frame(params))
    elif command == "render" and params.get("mode") == "playblast":
        path = params.get("path")
    else:
        return None
    node = hou.node(path) if path else None
    return problem(node, _last_frame(params)) if node else None


def _last_frame(params):
    if params.get("frames") is not None:
        return max(timing.frame_list(params["frames"]))
    if params.get("frame_range"):
        return params["frame_range"][1]
    if params.get("mode") == "flipbook":
        return hou.playbar.frameRange()[1]
    if params.get("mode") in ("movie", "playblast"):
        return hou.playbar.playbackRange()[1]
    first = params["start"] if params.get("start") is not None else hou.frame()
    if params.get("mode") != "sheet":
        return hou.frame()
    return first + (params.get("count", 12) - 1) * params.get("step", 1)
