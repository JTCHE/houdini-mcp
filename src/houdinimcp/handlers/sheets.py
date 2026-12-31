"""Pictures over time: a contact sheet of frames, and a movie.

One still cannot show a fault that lives in time, and a sheet at a wide step
cannot either: each tile is another picture, and the eye has nothing to
follow. So the step is 1 by default, and a step over 2 gives a warning.

All frames come from one camera that does not move: a camera that frames each
frame on its own centres the subject every time, and all travel disappears.
"""
import math
import os
import subprocess
import time

import hou

from . import offscreen, timing, viewport

SLOW_STEP = 2


def _render(node_path, wanted, size, azimuth, elevation, fill, azimuths=None, bounds=None,
            camera=None, **look):
    """Draw the node at each frame. With `azimuths`, draw each frame from each
    of those angles: the paths come frame by frame, angle by angle. `bounds`
    [xmin, ymin, zmin, xmax, ymax, zmax] is the box to frame instead of the
    whole travel of the node. `camera` is a camera object node to look
    through instead."""
    node = hou.node(node_path)
    if node is None:
        raise ValueError(f"Node not found: {node_path}")
    # Every frame in order, the first time: a simulation must step forward,
    # and this pass is the one that measures the cook. The box holds the
    # whole travel, so one camera that does not move sees every frame.
    box = hou.BoundingBox()
    seconds = []
    with timing.keep_frame():
        for frame in wanted:
            hou.setFrame(frame)
            started = time.time()
            node.geometry()
            seconds.append({"frame": frame, "seconds": round(time.time() - started, 3)})
            box.enlargeToContain(offscreen._placed(node).boundingBox())
    if not box.isValid():
        raise ValueError(f"{node_path} cooked no geometry at frames {wanted[0]:g} to "
                         f"{wanted[-1]:g}.")
    if bounds:
        box = hou.BoundingBox(*bounds)
    aim = {key: look.pop(key, None) for key in ("target", "look_from", "radius")}
    named = look.pop("direction", None)
    if camera:
        aimed = [name for name, value in (("azimuth", azimuth), ("elevation", elevation),
                                          ("azimuths", azimuths), ("bounds", bounds),
                                          ("direction", named), *aim.items())
                 if value is not None]
        if aimed:
            raise ValueError(f"camera aims the view, and so do {', '.join(aimed)}. Give one.")
        return offscreen.draw([node], offscreen.camera_node(camera), wanted, size, **look), seconds
    if azimuths:
        drawn = []
        for frame in wanted:
            for angle in azimuths:
                view, _ = offscreen._aim(box, offscreen._orbit_direction(angle, elevation),
                                         fill=fill, **aim)
                drawn += offscreen.draw([node], view, [frame], size, **look)
        return drawn, seconds
    direction = offscreen._orbit_direction(azimuth, elevation) \
        if azimuth is not None or elevation is not None else (named or "persp")
    view, _ = offscreen._aim(box, direction, fill=fill, **aim)
    return offscreen.draw([node], view, wanted, size, **look), seconds


def _label(image, text):
    from PIL import ImageDraw
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 8 + 7 * len(text), 16), fill=(0, 0, 0))
    draw.text((4, 2), text, fill=(255, 255, 255))


def sheet(node_path, frames=None, start=None, step=1, count=12, columns=None,
          tile_width=320, background=96, reference=None, azimuth=None, elevation=None,
          fill=0.9, output=None, **look):
    """A contact sheet: the node at each frame, in a grid, with the frame
    number on each tile, and a reference picture first when one is given."""
    from PIL import Image
    wanted = timing.frame_list(frames) if frames is not None else \
        [float(start if start is not None else hou.frame()) + float(step or 1) * index
         for index in range(int(count or 12))]
    size = (int(tile_width), int(tile_width) * 3 // 4)
    tiles = []
    if reference:
        if not os.path.isfile(reference):
            raise ValueError(f"There is no reference picture at {reference}.")
        picture = Image.open(reference).convert("RGB")
        picture.thumbnail(size)
        tile = Image.new("RGB", size, (background,) * 3)
        tile.paste(picture, ((size[0] - picture.width) // 2, (size[1] - picture.height) // 2))
        _label(tile, "reference")
        tiles.append(tile)
    drawn, seconds = _render(node_path, wanted, size, azimuth, elevation, fill, **look)
    angles = look.get("azimuths") or [None]
    labels = [f"{frame:g}" + (f" az {angle:g}" if angle is not None else "")
              for frame in wanted for angle in angles]
    for label, path in zip(labels, drawn):
        tile = offscreen.over_grey(path, background)
        _label(tile, label)
        tiles.append(tile)

    columns = int(columns or math.ceil(math.sqrt(len(tiles))))
    board = _board(tiles, columns, background)
    output = os.path.abspath(output or viewport.new_file("mcp_sheet", ".png"))
    board.save(output)
    report = {"filepath": output, "frames": wanted, "columns": columns, "tile": list(size),
              "cook_seconds": seconds}
    steps = [b - a for a, b in zip(wanted, wanted[1:])]
    if steps and max(steps) > SLOW_STEP:
        report["warning"] = (f"The step is {max(steps):g} frames. Past {SLOW_STEP}, each tile "
                             f"is another picture and movement cannot be read. Use a short "
                             f"range at step 1.")
    return report


def _board(tiles, columns, background=96):
    from PIL import Image
    width, height = tiles[0].size
    rows = math.ceil(len(tiles) / columns)
    board = Image.new("RGB", (columns * width, rows * height), (background,) * 3)
    for index, tile in enumerate(tiles):
        board.paste(tile, ((index % columns) * width, (index // columns) * height))
    return board


def of_files(files, labels, tile_width=426):
    """A contact sheet of pictures that exist, with a label on each one."""
    from PIL import Image
    tiles = []
    for path, label in zip(files, labels):
        tile = Image.open(path).convert("RGB")
        tile.thumbnail((tile_width, tile_width))
        _label(tile, label)
        tiles.append(tile)
    output = viewport.new_file("mcp_sheet", ".jpg")
    _board(tiles, math.ceil(math.sqrt(len(tiles)))).save(output, quality=88)
    return output


def movie(node_path, frames=None, fps=24, resolution=None, background=96, azimuth=None,
          elevation=None, fill=0.9, output=None, **look):
    """An MP4 of the node over the frames, or over the playbar range. The size
    is `resolution`, with the height from the camera when only the width is
    given."""
    if frames is None:
        first, last = hou.playbar.frameRange()[:2]
        frames = {"start": first, "end": last}
    wanted = timing.frame_list(frames)
    camera = look.get("camera")
    width, height = offscreen.picture_size(resolution, camera and offscreen.camera_node(camera),
                                           default=(640, 480))
    # The encoder refuses an odd width or height.
    size = (width // 2 * 2, height // 2 * 2)
    drawn, seconds = _render(node_path, wanted, size, azimuth, elevation, fill, **look)
    folder = os.path.dirname(drawn[0])
    for index, (frame, path) in enumerate(zip(wanted, drawn)):
        tile = offscreen.over_grey(path, background)
        _label(tile, f"{frame:g}")
        tile.save(os.path.join(folder, f"movie.{index:05d}.png"))
    output = os.path.abspath(output or viewport.new_file("mcp_movie", ".mp4"))
    result = subprocess.run(
        [_encoder(), "-y", "-loglevel", "error", "-framerate", str(fps),
         "-i", os.path.join(folder, "movie.%05d.png"), "-c:v", "libopenh264",
         "-pix_fmt", "yuv420p", output], capture_output=True, text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode != 0 or not os.path.isfile(output):
        raise RuntimeError(f"The encoder failed: {result.stderr.strip()[-600:]}")
    return {"filepath": output, "frames": len(wanted), "first": wanted[0],
            "last": wanted[-1], "fps": fps, "size": list(size),
            "cook_seconds": round(sum(entry["seconds"] for entry in seconds), 3)}


def _encoder():
    """The ffmpeg that ships with Houdini. It has libopenh264, not libx264."""
    shipped = os.path.join(hou.getenv("HFS"), "bin",
                           "hffmpeg.exe" if os.name == "nt" else "hffmpeg")
    if not os.path.isfile(shipped):
        raise RuntimeError(f"There is no hffmpeg at {shipped}.")
    return shipped
