"""Make a picture of the scene, and say what the window shows.

Without a GUI there is no viewport. Then an OpenGL ROP draws the same picture,
so the same call answers in hython and in a Houdini with a window.
"""
import inspect
import os

import hou

from . import unknown_mode
from ..server import user_update_mode
from ..handlers import hidden_viewer, network_view, offscreen, pixels, sheets, viewport
from ..rules import playblasts

MUTATES = True  # a capture moves the flags and the frame, and puts them back after

MODES = ("viewport", "quad", "camera", "flipbook", "sheet", "movie", "network")

# The arguments that each mode reads, besides mode and output. An argument
# that the mode does not read is an error: a dropped argument gives a picture
# that looks like the answer and is not.
VIEW = {"node", "camera", "direction", "shading", "renderer", "frame", "target",
        "look_from", "radius", "fill", "frames", "frame_range", "resolution", "azimuth",
        "elevation", "settle", "force_update"}
DRAWN = {"node", "camera", "frames", "background", "azimuth", "elevation", "fill",
         "color_by", "color_range", "contour", "slab", "vectors", "direction", "target",
         "look_from", "radius"}
READS = {
    "viewport": VIEW, "camera": VIEW, "flipbook": VIEW,
    "quad": VIEW - {"direction", "camera"},
    "sheet": DRAWN | {"start", "step", "count", "columns", "tile_width", "reference",
                      "azimuths", "bounds"},
    "movie": DRAWN | {"frame_range", "fps", "resolution"},
    "network": {"node", "paths"},
}
# The OpenGL ROP that draws without a window has no viewer to set.
NO_WINDOW = {"renderer", "frame", "settle", "force_update"}


def run(mode="viewport", node=None, output=None, camera=None, direction=None,
        shading=None, renderer=None, frame=None, target=None, look_from=None,
        radius=None, fill=0.9, frame_range=None, frames=None,
        resolution=None, azimuth=None, elevation=None, start=None, step=1,
        count=12, columns=None, tile_width=320, background=96, reference=None,
        color_by=None, color_range=None, fps=24, contour=None, slab=None,
        vectors=None, settle=None, azimuths=None, bounds=None, paths=None,
        force_update=False):
    if mode not in MODES:
        raise unknown_mode(mode, MODES)
    given = dict(locals())
    film = mode == "flipbook" and viewport.is_movie(output)
    _refuse_unread(mode, given, film)
    if mode == "network":
        return {**network_view.capture(node, paths, output), "window_state": _state()}
    if mode in ("sheet", "movie"):
        # An OpenGL ROP draws these with or without a window, so the call is
        # the same in both.
        if not node:
            raise ValueError(f"mode '{mode}' needs `node`.")
        shared = dict(node_path=node, background=background, azimuth=azimuth,
                      elevation=elevation, fill=fill, color_by=color_by,
                      color_range=color_range, contour=contour, slab=slab,
                      vectors=vectors, output=output, direction=direction,
                      target=target, look_from=look_from, radius=radius, camera=camera)
        if mode == "sheet":
            return sheets.sheet(frames=frames, start=start, step=step, count=count,
                                columns=columns, tile_width=tile_width,
                                reference=reference, azimuths=azimuths, bounds=bounds,
                                **shared)
        return sheets.movie(frames=_span(frames, frame_range), fps=fps,
                            resolution=resolution, **shared)
    if mode == "camera" and not camera:
        raise ValueError("mode 'camera' needs the path of a camera node.")
    if film and hidden_viewer.needed():
        changed = {name: value for name, value in given.items() if value != _defaults()[name]}
        changed["output"] = os.path.abspath(output)
        if not (frames or frame_range):
            changed["frame_range"] = list(hou.playbar.frameRange())
        return hidden_viewer.capture(changed)
    if film and not hou.isUIAvailable():
        raise ValueError("A movie of the viewport needs a Houdini with a window. Save the "
                         "scene, call session with action='start_gui' and hip, then make "
                         "this call again.")
    if not hou.isUIAvailable():
        # No window, so no viewport. An OpenGL ROP draws without one, and the
        # arguments mean the same thing, so the caller writes the same call.
        shared = dict(node_path=node, frames=_span(frames, frame_range),
                      resolution=resolution, camera=camera, target=target,
                      look_from=look_from, radius=radius, fill=fill, shading=shading,
                      azimuth=azimuth, elevation=elevation)
        if mode == "quad":
            images = []
            for name in ("top", "front", "right", "persp"):
                try:
                    images.append({"view": name, **offscreen.capture(
                        output=viewport._numbered(output, name), direction=name, **shared)})
                except offscreen.Empty as error:
                    # A flat thing seen from its edge draws nothing, and the
                    # other views still show it.
                    images.append({"view": name, "empty": str(error)})
            drawn = [image for image in images if "filepath" in image]
            if not drawn:
                raise offscreen.Empty("The OpenGL ROP drew nothing from any of the four "
                                      "views. The geometry is empty.")
            result = {"images": images, "filepath": drawn[-1]["filepath"]}
        else:
            result = offscreen.capture(output=output, direction=direction or "persp", **shared)
        return _checked({**result, "window_state": _state()}, settle)

    if mode == "flipbook" and not (frames or frame_range):
        frame_range = list(hou.playbar.frameRange())
    return _with_state(viewport.capture(
        mode=mode, node=node, output=output, camera=camera,
        direction=direction, shading=shading, renderer=renderer, frame=frame,
        target=target, look_from=look_from, radius=radius, fill=fill,
        frame_range=frame_range, frames=frames, resolution=resolution,
        azimuth=azimuth, elevation=elevation, settle=settle, fps=fps,
        force_update=force_update), settle, force_update)


def _defaults():
    return {name: parameter.default
            for name, parameter in inspect.signature(run).parameters.items()}


def _refuse_unread(mode, given, film):
    """Raise for each argument that differs from its default and that `mode`
    does not read."""
    defaults = _defaults()
    reads = READS[mode] | {"mode", "output"} | ({"fps"} if film else set())
    window = mode in ("viewport", "quad", "camera", "flipbook") and not hou.isUIAvailable() \
        and not film
    if window:
        reads = reads - NO_WINDOW
    unread = sorted(name for name, default in defaults.items()
                    if given[name] != default and name not in reads)
    if unread:
        raise ValueError(f"mode '{mode}' does not read {', '.join(unread)}"
                         + (" in a Houdini with no window: an OpenGL ROP draws the picture, "
                            "and it has no viewer." if window else ".")
                         + f" It reads: {', '.join(sorted(reads - {'mode'}))}.")


def _with_state(capture, settle, force_update):
    """A viewport capture waits in the event loop (see server._step), so the
    state of the window is read when it ends."""
    result = yield from capture
    if "movie" in result:
        playblasts.drew(result["movie"], result["frame_range"])
    result = _checked({**result, "window_state": _state()}, settle)
    if result["window_state"].get("update_mode") == "Manual" and not force_update:
        result.setdefault("warnings", []).append(
            "Houdini is in Manual update mode: the viewer can show what cooked before your "
            "last edit. Capture with force_update=True to update it first.")
    return result


def _checked(result, settle=None):
    """Add a warning for each picture that is one colour to the eye. A picture
    like that is not an error: it is what the view shows, and the warning names
    what to try next."""
    for path in _pictures(result):
        spread = pixels.spread(path)
        if spread >= pixels.FLAT:
            continue
        result.setdefault("warnings", []).append(
            f"{path} is almost one colour (brightness spread {spread} of 255): it shows "
            f"nothing of the scene. Likely causes: the camera is inside a volume or an "
            f"object; the exposure or the background hides the scene; the display flag is "
            f"on another node (see window_state.flags); the frame holds nothing yet. Next: "
            f"capture with `node` set to the node to show, or mode 'sheet' with `node`."
            + (f" A renderer such as Karma needs time to draw: give a larger settle than "
               f"{settle}." if settle else ""))
    return result


def _pictures(result):
    images = result.get("images") or [result]
    return [image["filepath"] for image in images
            if os.path.isfile(image.get("filepath") or "")]


def _span(frames, frame_range):
    """The frames to draw: a list, a number, or the range between two numbers."""
    if frames is not None:
        return frames
    if frame_range:
        return {"start": frame_range[0], "end": frame_range[-1]}
    return None


def _state():
    """What the session shows now: frame, selection, the network in front, and
    which nodes carry the display, the render and the template flag."""
    state = {"frame": hou.frame(), "hip_file": hou.hipFile.path(),
             "selected": [node.path() for node in hou.selectedNodes()],
             "ui_available": hou.isUIAvailable()}
    if not hou.isUIAvailable():
        return state
    state["update_mode"] = user_update_mode()
    editor = hou.ui.paneTabOfType(hou.paneTabType.NetworkEditor)
    state["network"] = editor.pwd().path() if editor else None
    try:
        state["viewport"] = viewport.get_viewport_info()
    except Exception as error:
        state["viewport"] = f"unavailable: {error}"
    viewer = hou.ui.paneTabOfType(hou.paneTabType.SceneViewer)
    state["flags"] = _flags(viewer.pwd() if viewer else
                            (editor.pwd() if editor else None))
    return state


def _flags(network):
    """Which node the picture actually shows.

    A picture that does not change after an edit is almost always a display
    flag on another node, so the answer names the flagged nodes every time.
    """
    if not network:
        return None
    found = {"network": network.path()}
    for name, read in (("display", "displayNode"), ("render", "renderNode")):
        try:
            node = getattr(network, read)()
        except AttributeError:
            continue
        found[name] = node.path() if node else None
    # At object level no single node carries the flag: each object carries its
    # own, and an object that is off is why the picture is empty.
    if "display" not in found:
        found["displayed"] = _flagged(network, "isDisplayFlagSet")
    found["template"] = _flagged(network, "isTemplateFlagSet")
    return found


def _flagged(network, test):
    """The children of a network whose flag is on."""
    on = []
    for child in network.children():
        try:
            if getattr(child, test)():
                on.append(child.path())
        except AttributeError:
            continue
    return on
