"""cook — make Houdini compute, over frames, and report what it cost."""
from typing import Any, Dict, List, Union

from mcp.types import ToolAnnotations

from ..connection import call_json

# cache_clear removes files on disk.
ANNOTATIONS = ToolAnnotations(readOnlyHint=False, destructiveHint=True,
                              idempotentHint=False, openWorldHint=False)

# A cache of a long simulation runs for hours. The wait ends with the cook,
# or with session action='interrupt'.
COOK_SECONDS = 24 * 3600.0

PARAMS = {
    "paths": "The node, or a list.",
    "frame_range": "cook, cache_write: [start, end]. cache_write: without it, the range of the "
                   "node.",
    "frames": 'cook: one frame, a list, or {"start": 1001, "end": 1010, "step": 2}. The '
              "playbar does not move.",
    "num_steps": "sim_step: how many frames.",
    "parameters": 'Values to write before the cook: {"/obj/geo1/pyro": {"divsize": 0.05}}.',
    "override_reason": "cache_write, with the house rule playblast-caches: why this cache needs "
                       "no playblast. The user reads it.",
    "overwrite": "cache_write: replace the files that are on disk. Only when the user asked "
                 "for it: else set the next version.",
    "force": "Cook even when Houdini thinks the node is up to date.",
}


def tool(paths: Union[str, List[str]], mode: str = "cook",
         frame_range: List[float] = None,
         frames: Union[float, List[float], Dict[str, float]] = None,
         num_steps: int = 1, parameters: Dict[str, Dict[str, Any]] = None,
         force: bool = True, override_reason: str = None,
         overwrite: bool = False) -> str:
    """Cook nodes, and report what they said and what it cost. One call runs a
    test: write `parameters`, cook a range, read the seconds of each frame. Do
    not loop over frames in execute: the viewport cooks the same nodes, and that
    can leave false errors inside a solver.

    mode:
      "cook" — cook the nodes, over frames if given. `per_frame` has the counts and
          the bounds of each SOP. When `ok` is false, `failed` names the node that
          broke, often upstream or inside of the one you cooked.
      "cache_write" — write a file cache. A missing frame on disk is an error.
          When the result has `playblast`, make that capture call.
      "cache_clear" — remove the cached files of the node.
      "sim_step" — step a DOP network.
      "sim_reset" — clear the cache of a DOP network or a solver SOP. Do it after
          each change inside a solver, or the node gives its old result with no
          error. On a solver SOP it also cooks the start frame, and fails when
          that is empty while the sources are not.
      "recook" — cook again each node under `paths` with an error or a warning, and
          say which messages were stale. Use it when an error names a cause that
          the network does not have.

    The call waits for the cook, and Houdini answers no other call until it
    ends. session action 'interrupt' stops it.
    """
    return call_json("cook", locals(), timeout=COOK_SECONDS)
