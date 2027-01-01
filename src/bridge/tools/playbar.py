"""playbar — the current frame, the frame range, and playback."""
from mcp.types import ToolAnnotations

from ..connection import call_json

ANNOTATIONS = ToolAnnotations(readOnlyHint=False, destructiveHint=False,
                              idempotentHint=True, openWorldHint=False)

PARAMS = {
    "frame": "frame: the frame to go to.",
    "start": "range, playback: the first frame.",
    "end": "range, playback: the last frame.",
    "action": 'play: "play", "stop", "next", "previous", "start" or "end".',
}


def tool(mode: str = "get", frame: float = None, start: float = None,
         end: float = None, action: str = None) -> str:
    """Read or set the time of the session. Only to read another frame, give the
    inspect tools `frames`: a frame that you set here stays for the person.

    mode:
      "get" — the current frame and time.
      "frame" — go to a frame.
      "range" — the scene frame range. It changes what a flipbook and a ROP that
          follows $FSTART and $FEND cover.
      "playback" — the playback range inside the scene range.
      "play" — run `action`. It needs a window.
    """
    return call_json("playbar", locals())
