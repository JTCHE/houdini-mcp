"""render — ROP nodes: make one, start it, and follow the work."""
import json
import os
import subprocess
import sys
from typing import List, Union

from mcp.types import ToolAnnotations

from .. import jobs
from ..connection import call_json, is_headless

ANNOTATIONS = ToolAnnotations(readOnlyHint=False, destructiveHint=False,
                              idempotentHint=False, openWorldHint=False)

PARAMS = {
    "mode": 'One of "start", "playblast", "progress", "settings", "create", "watch", "stats", '
            '"compare".',
    "path": "start, progress, settings: the ROP node. playblast: the SOP node to draw.",
    "frame_range": "start: [start, end] or [start, end, step]. Without it the ROP renders "
                   "its own range.",
    "res_scale": "start: a fraction of the resolution for this render only, 0.5 is half.",
    "wait": "start: return when every image is complete, with its render stats.",
    "background": "start: render the saved .hip file in a separate hython, so Houdini "
                  "stays free. The scene must have no unsaved changes. In a headless "
                  "session: a job that renders the scene as it is in the session. "
                  "playblast: return at once with the pid and the log.",
    "camera": "start, playblast: the camera for this render only. An OBJ camera, or a LOP "
              "camera as '<LOP node>:<prim path>' (scene_overview mode 'cameras').",
    "movie": "start (OpenGL ROP), playblast: the .mp4 file to write from the frames.",
    "fps": "start, playblast: the frame rate of the movie. Default: the scene's.",
    "backdrop": "start, playblast: what the alpha of the frames goes over in the movie: "
                'a viewport colour scheme ("dg", "light", ...), one RGB from 0 to 1, or '
                '[top RGB, bottom RGB]. Default "dg", the Dark Grey viewport.',
    "rop": "playblast: an OpenGL ROP whose camera, lights and size to use, as it is.",
    "resolution": "playblast: [width, height]. Default: the size of the ROP.",
    "review_png": "start with wait: also write each image through the default OCIO "
                  "display and view, as <name>_review.png.",
    "reference": "compare: the image to compare `output_path` with.",
    "render_type": 'create: the ROP kind, for example "opengl", "karma", "mantra" or "ifd".',
    "name": "create: the name of the new ROP.",
    "parent_path": "create: the network that gets the ROP.",
    "output_path": "start: the image file for this render only (put $F4 in it for a range). "
                   "watch, stats, compare: the image file.",
}

PROCESS_NAMES = ("husk", "mantra-bin")


def tool(mode: str = "start", path: str = None, frame_range: List[float] = None,
         render_type: str = "opengl", name: str = None, parent_path: str = "/out",
         output_path: str = None, res_scale: float = None, wait: bool = False,
         reference: str = None, background: bool = False, camera: str = None,
         movie: str = None, fps: float = None,
         backdrop: Union[str, List[float], List[List[float]]] = None, rop: str = None,
         resolution: List[int] = None, review_png: bool = False) -> str:
    """Start a render, read its settings, or watch it run.

    Use it for a final picture through a ROP node. For a fast look at the
    viewport, use capture instead: it is much quicker.

    mode:
        "start"    — render the ROP at `path`. `frame_range` is [start, end];
                     without it the node renders its own range. `output_path`
                     and `res_scale` hold for this render only: the ROP keeps
                     the output and the size of the user. Use them for test
                     renders. `wait=true` returns when every image is
                     complete (husk ended; up to about 28 minutes), with the
                     render stats of the last one. Without wait, husk can go
                     on after the call. `background=true` renders the saved
                     .hip file in a separate hython and returns at once with
                     its pid and log: the session stays free for the user
                     and for other calls while the stage cooks and husk
                     renders. Follow it with "watch". In a headless session it
                     is a job of that session instead: it returns a job id, it
                     waits behind a job that runs, and execute mode 'job'
                     reads it.
                     An OpenGL ROP: the result has the seconds per frame and
                     `pixels` (the share of pixels with alpha 0, the share of
                     drawn pixels at full white), and a warning for an empty,
                     flat or clamped frame: such a ROP can write empty frames
                     with no error. `movie` writes an .mp4 with the alpha put
                     over `backdrop`. Other ROPs: `colour` is the OCIO config,
                     the rendering space and the default display and view; a
                     PNG or JPEG output gets a warning, because the renderer
                     writes scene linear values into it with no view
                     transform. Render to EXR with `review_png=true` for a
                     picture to judge colour.
        "playblast" — draw the SOP node at `path` through `camera` (or the
                     camera of the OpenGL ROP `rop`) into a movie, in a
                     separate hython that opens the saved .hip file. The
                     scene gets no node: the object that merges the SOP, the
                     ROP and a distant light (when /obj has no light) live
                     only in that hython. Returns the movie, the seconds per
                     frame, the point and primitive counts of the SOP at the
                     first frame, and the pixel statistics.
        "progress" — what the ROP reports about the render.
        "settings" — the output file, the camera, the resolution and the
                     range of the ROP; the render delegate that really runs
                     (`engine` cpu or xpu, and `engine_from`: the ROP
                     renderer, else husk:default_delegate on the render
                     settings prim); a warning when a Karma settings node
                     says another engine; and the changed Karma settings,
                     split into the ones that engine reads and the ones it
                     ignores, with the reason. Karma XPU shows the CPU
                     Quality controls and ignores them; its Limits tab
                     counts. parm_set and execute warn on a write that the
                     engine of the node ignores.
        "create"   — make a ROP of `render_type` ("opengl", "karma", "mantra",
                     "ifd", …) named `name` under `parent_path`.
        "watch"    — count the husk and mantra processes on this machine, and
                     say whether the file at `output_path` is there and how big
                     it is. This mode does not need Houdini, so it also works
                     while Houdini is busy with the render.
        "stats"    — what husk wrote into the image at `output_path`
                     (husk:render_stats): render time, the engine that really
                     ran, each XPU device with its share of the samples,
                     shader compiles, peak memory, the AOVs. A GPU at 0 %
                     with compiles in progress is not a slow GPU.
        "compare"  — the mean and the largest absolute difference of each AOV
                     of `output_path` against `reference`, to tune samples
                     against a clean render.

    Returns JSON. A render that writes no file, with no process running, has
    failed: read the node with cook to see the error.
    """
    if mode == "watch":
        return json.dumps(_watch(output_path), separators=(",", ":"))
    params = {"mode": mode, "path": path, "frame_range": frame_range,
              "render_type": render_type, "name": name, "parent_path": parent_path,
              "output_path": output_path, "res_scale": res_scale, "wait": wait,
              "reference": reference, "background": background, "camera": camera,
              "movie": movie, "fps": fps, "backdrop": backdrop, "rop": rop,
              "resolution": resolution, "review_png": review_png}
    if mode == "start" and background and is_headless():
        return jobs.start("render", {**params, "background": False})
    return call_json("render", params, timeout=1800.0)


def _watch(output_path):
    processes = _render_processes()
    report = {"rendering": bool(processes), "process_count": len(processes),
              "processes": processes}
    if output_path is not None:
        there = os.path.exists(output_path)
        report["output_file"] = {"exists": there}
        if there:
            report["output_file"]["size_bytes"] = os.path.getsize(output_path)
    return report


def _render_processes():
    """The husk and mantra processes of this machine, from the OS."""
    windows = sys.platform == "win32"
    # tasklist /V also reads every window title, which takes tens of seconds on
    # a busy machine. The short form is enough to count the renders.
    command = ["tasklist", "/FO", "CSV"] if windows else ["ps", "aux"]
    result = subprocess.run(command, capture_output=True, text=True, timeout=30)

    processes = []
    for line in result.stdout.splitlines()[1:]:
        for name in PROCESS_NAMES:
            if name not in line.lower():
                continue
            if windows:
                parts = line.strip('"').split('","')
                processes.append({"name": parts[0] if parts else name,
                                  "pid": parts[1] if len(parts) > 1 else "?",
                                  "memory": parts[4] if len(parts) > 4 else "?"})
            else:
                columns = line.split(None, 10)
                processes.append({"name": name,
                                  "pid": columns[1] if len(columns) > 1 else "?",
                                  "cpu_time": columns[9] if len(columns) > 9 else "?",
                                  "command": columns[10] if len(columns) > 10 else line.strip()})
    return processes
