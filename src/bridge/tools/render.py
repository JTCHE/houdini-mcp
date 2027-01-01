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
    "path": "start, progress, settings: the ROP. playblast: the SOP to draw.",
    "frame_range": "start, playblast: [start, end] or [start, end, step]. Without it, the "
                   "range of the ROP.",
    "res_scale": "start: a fraction of the resolution, 0.5 is half.",
    "wait": "start: return when every image is complete, with its render stats.",
    "background": "start: render the saved .hip file in a separate hython, so Houdini stays "
                  "free. In a headless session: a job of that session, to read with execute "
                  "mode 'job'. playblast: return at once with the pid and the log.",
    "camera": "start, playblast: an OBJ camera, or a LOP camera as '<LOP node>:<prim path>'.",
    "movie": "start (OpenGL ROP), playblast: the .mp4 file to write from the frames.",
    "fps": "start, playblast: the frame rate of the movie. Default: the scene's.",
    "backdrop": "start, playblast: what the alpha goes over in the movie: a viewport colour "
                'scheme ("dg", "light", ...), one RGB from 0 to 1, or [top RGB, bottom RGB].',
    "rop": "playblast: an OpenGL ROP whose camera, lights and size to use.",
    "resolution": "playblast: [width, height]. Default: the size of the ROP.",
    "review_png": "start with wait: also write each image through the default OCIO display and "
                  "view, as <name>_review.png.",
    "reference": "compare: the image to compare `output_path` with.",
    "output_path": "start: the image file (put $F4 in it for a range). watch, stats, compare: "
                   "the image file to read.",
}

PROCESS_NAMES = ("husk", "mantra-bin")


def tool(mode: str = "start", path: str = None, frame_range: List[float] = None,
         output_path: str = None, res_scale: float = None, wait: bool = False,
         reference: str = None, background: bool = False, camera: str = None,
         movie: str = None, fps: float = None,
         backdrop: Union[str, List[float], List[List[float]]] = None, rop: str = None,
         resolution: List[int] = None, review_png: bool = False) -> str:
    """Start a render, read its settings, or watch it run. For a fast look, use
    capture.

    mode:
      "start" — render the ROP at `path`. The arguments hold for this render only:
          the ROP keeps its settings. Without `wait`, husk can go on after the
          call: follow it with "watch". An OpenGL ROP gives `pixels`, and a
          warning for an empty, flat or clamped frame. Other ROPs give `colour`,
          the OCIO state: a PNG or JPEG gets scene linear values with no view
          transform, so render to EXR with `review_png` to judge colour.
      "playblast" — draw a SOP through `camera`, or the camera of `rop`, into a
          movie, in a separate hython that opens the saved .hip file. The scene
          gets no node.
      "progress" — what the ROP reports about the render.
      "settings" — output, camera, resolution and range; the engine that really
          runs; and the changed Karma settings that this engine reads, and those
          it ignores. Karma XPU ignores the CPU Quality controls: its Limits tab
          counts.
      "watch" — the husk and mantra processes, and the file at `output_path`. It
          works while Houdini is busy.
      "stats" — what husk wrote into an image: render time, the engine that ran,
          the share of each XPU device, shader compiles, peak memory, AOVs. A GPU
          at 0 % with compiles in progress is not a slow GPU.
      "compare" — the mean and the largest difference of each AOV of `output_path`
          from `reference`, to tune samples against a clean render.

    To make a ROP, use node_edit. A render that writes no file, with no process
    running, has failed: cook the node to see the error.
    """
    params = dict(locals())
    if mode == "watch":
        return json.dumps(_watch(output_path), separators=(",", ":"))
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
