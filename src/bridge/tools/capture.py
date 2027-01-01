"""capture — look at the scene: a picture of the viewport, and the window state."""
import json
import os
from typing import Dict, List, Union

from mcp.server.mcpserver import Image

from mcp.types import ToolAnnotations

from ..connection import HoudiniError, build_mismatch, call

# The viewer of the user does not change, and the flags and the playbar go
# back after the picture. Only the picture file is written.
ANNOTATIONS = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True,
                              openWorldHint=False)

PARAMS = {
    "node": "The node to draw: the picture shows its network, and frames it without `frame`. "
            "network: the network to draw.",
    "output": "The file to write. Without it, a temporary file.",
    "camera": "The camera to look through: a camera object, or on a LOP network a USD camera "
              "prim. sheet, movie: a camera object.",
    "direction": '"top", "front", "left", "right", "back", "bottom" or "persp".',
    "shading": '"smooth", "smooth_wire", "flat" or "wireframe".',
    "renderer": 'The Hydra renderer on a LOP network, for example "Karma CPU". An unknown '
                "name lists the ones available.",
    "frame": 'What to frame: "selection", "all", or a node path.',
    "target": "[x, y, z]: the point that the view turns around.",
    "look_from": "[x, y, z]: the point that the view looks from.",
    "radius": "The distance between target and look_from.",
    "fill": "How much of the picture the framed thing takes, up to 1.0.",
    "frame_range": "flipbook, movie: [start, end].",
    "frames": 'One frame, a list, or {"start": 1, "end": 10, "step": 2}: one picture for each. '
              "sheet: the frames of the tiles.",
    "resolution": "[width] or [width, height] in pixels. The height follows the shape of the "
                  "view.",
    "azimuth": "Degrees around the up axis. 0 looks from the front.",
    "elevation": "Degrees above the ground, with azimuth.",
    "start": "sheet: the first frame. Without it, the current frame.",
    "step": "sheet: the frames between tiles. Over 2 hides movement.",
    "count": "sheet: how many tiles, when frames is not given.",
    "columns": "sheet: tiles in each row.",
    "tile_width": "sheet: the width of each tile in pixels.",
    "background": "sheet, movie: the grey of the background, 0-255.",
    "reference": "sheet: a picture file to put in the first tile, to compare.",
    "color_by": "sheet, movie: colour the points by this attribute, blue at the low end of "
                "color_range and red at the high end. A vector uses its length.",
    "color_range": "[low, high] for color_by. Without it, [0, 1].",
    "fps": "movie, flipbook to an .mp4: frames per second.",
    "contour": "sheet: a step. Draw the lines of equal value of color_by, for example the "
               "shells of a distance field.",
    "slab": '[axis, thickness], for example ["z", 0.1]: draw only a thin cut through the '
            "middle.",
    "vectors": "sheet: a scale. Draw the color_by vector as a line from the points.",
    "azimuths": "sheet: draw each frame from each of these angles. One frame and 8 angles is a "
                "turntable.",
    "bounds": "sheet: [xmin, ymin, zmin, xmax, ymax, zmax], the box to frame.",
    "paths": "network: the items to frame. Without it, all.",
    "settle": "Seconds that a renderer such as Karma draws before each picture: 20 to 30 gives "
              "a clean frame. It needs no husk and no render license.",
    "force_update": "Update the viewer first, when Houdini is in Manual update mode.",
}

# A picture larger than this goes back as a path, because the message that
# holds it must stay small enough for the client to read.
MAX_INLINE_BYTES = 1_500_000
# The longest that one frame of a heavy volume takes to load and to draw.
FLIPBOOK_FRAME_SECONDS = 30
# A hidden Houdini starts and loads the scene before the first frame.
FLIPBOOK_START_SECONDS = 900


def tool(mode: str = "viewport", node: str = None, output: str = None,
         camera: str = None, direction: str = None, shading: str = None,
         renderer: str = None, frame: str = None,
         target: List[float] = None, look_from: List[float] = None,
         radius: float = None, fill: float = 0.9,
         frame_range: List[float] = None,
         frames: Union[float, List[float], Dict[str, float]] = None,
         resolution: List[int] = None, azimuth: float = None,
         elevation: float = None, start: float = None, step: float = 1,
         count: int = 12, columns: int = None, tile_width: int = 320,
         background: int = 96, reference: str = None, color_by: str = None,
         color_range: List[float] = None, fps: float = 24, contour: float = None,
         slab: List[Union[str, float]] = None,
         vectors: float = None, settle: float = None,
         azimuths: List[float] = None, bounds: List[float] = None,
         paths: List[str] = None, force_update: bool = False) -> list[Image | str]:
    """Make a picture of the scene, or of the network editor, and look at it. Do
    it before you report that a task is done: numbers do not tell you that a
    result looks wrong. For a final picture, use render.

    With no argument it grabs the viewer of the user as it is. Any argument that
    changes the view draws in a private viewer that closes after: the viewer, the
    flags and the playbar of the user do not change.

    mode:
      "viewport" — one picture of the viewport.
      "quad" — four pictures: top, front, right and perspective.
      "camera" — through `camera`.
      "flipbook" — a sequence over `frame_range`. Returns the files. With an
          `output` that ends in .mp4 it is a playblast: a movie with fire and
          smoke as the viewport shows them, and a contact sheet for you. Save the
          scene first: a hidden Houdini loads the file from disk. For many movies
          of a heavy scene, session action 'start_gui' loads it once.
      "sheet" — `node` at many frames on one picture, from one fixed camera, with
          the cook seconds of each frame. Look at a short range at step 1. With
          one frame and `color_by`, it shows where a point attribute lives.
      "movie" — `node` over `frames` or `frame_range` as an MP4.
      "network" — a drawing of the network `node`: nodes, names, flags, wires,
          dots, boxes and notes. It needs no window.

    sheet and movie draw with an OpenGL ROP, and so does every mode in a Houdini
    with no window. Its colours are not those of the viewport: fire clips to
    yellow. To judge a look, use a flipbook to an .mp4.

    Returns the picture, and the state of the window: frame, file, selection,
    update mode, the view of the user, and the nodes with the display, render
    and template flags. A picture that does not change after an edit is almost
    always a display flag on another node. A picture that is almost one colour
    comes back with the likely causes.
    """
    result = call("capture", locals(),
                  timeout=300.0 + (settle or 0) * 1.5 * _count(frames)
                  + (FLIPBOOK_START_SECONDS
                     + FLIPBOOK_FRAME_SECONDS * _count(frames or _span(frame_range))
                     if mode == "flipbook" else 0))

    film = mode == "flipbook" and str(output or "").lower().endswith(".mp4")
    if film and not result.get("movie"):
        # An older plugin takes the .mp4 for the name of a picture.
        raise HoudiniError(f"No movie was written to {output}. {build_mismatch() or ''} To draw "
                           f"it now, save the scene and use a new Houdini: session "
                           f"action='start_gui' with hip, then this call again.")
    contents = []
    if film or mode not in ("flipbook", "movie"):
        for path in _paths(result):
            contents.append(_picture(path, result))
    return [item for item in contents if item is not None] + \
           [json.dumps(result, separators=(",", ":"), default=str)]


def _span(frame_range):
    return {"start": frame_range[0], "end": frame_range[-1]} if frame_range else None


def _count(frames) -> int:
    """How many pictures `frames` asks for, to size the wait."""
    if isinstance(frames, list):
        return len(frames)
    if isinstance(frames, dict):
        step = abs(float(frames.get("step") or 1))
        return int(abs(float(frames.get("end", frames["start"])) - float(frames["start"]))
                   / step) + 1
    return 1


def _paths(result) -> list:
    """Every file the capture wrote. A quad capture writes four."""
    images = result.get("images")
    if images:
        return [image.get("filepath") for image in images if image.get("filepath")]
    one = result.get("filepath") or result.get("path")
    return [one] if one else []


def _picture(path, result):
    """The image itself when this machine can read it and it is small enough."""
    if not os.path.exists(path):
        result.setdefault("not_inline", []).append(
            f"Houdini wrote {path}, and this machine cannot see it. "
            f"Houdini runs somewhere else.")
        return None
    size = os.path.getsize(path)
    if size > MAX_INLINE_BYTES:
        result.setdefault("not_inline", []).append(
            f"{path} is {size} bytes. Read it yourself, or capture a smaller "
            f"one with resolution=[800, 450].")
        return None
    return Image(path=path)
