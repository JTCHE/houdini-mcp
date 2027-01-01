"""scene_file — the .hip file on disk."""
from typing import List

from mcp.types import ToolAnnotations

from ..connection import call_json

# load drops the session and its undo history.
ANNOTATIONS = ToolAnnotations(readOnlyHint=False, destructiveHint=True,
                              idempotentHint=False, openWorldHint=False)

PARAMS = {
    "path": "save: the file to write; without it, the open file. save_next_version: a "
            "versioned file name to count from; without it, the open file. load: the .hip "
            "file. merge, list_file: the other .hip file.",
    "nodes": "merge: the nodes to bring. list_file: the networks to list; without it, the top.",
    "count": "undo, redo: how many steps.",
    "discard_changes": "load: drop the changes of the open scene that are not saved.",
    "override_reason": "save, save_next_version: save although a house rule refuses it, and say "
                       "why. The user reads it; tell it to the user as well.",
}


def tool(mode: str = "info", path: str = None, count: int = 1,
         nodes: List[str] = None, override_reason: str = None,
         discard_changes: bool = False) -> str:
    """Read, save or load the scene file, or step its undo history.

    mode:
      "info" — file name, frame range, counts, changes that are not saved, and
          `changed_on_disk`: another process wrote the open file.
      "save" — refused over an open file that another process changed.
      "save_next_version" — save as the version after the highest one in the
          folder: v012 -> v013. It never writes over a file.
      "load" — open a file. The session and its undo history go away.
      "undo" — each call that changes the scene is one step, a batch too. Returns
          the labels it undid and the next ones.
      "redo" — the reverse.
      "merge" — bring nodes from another file with their children. Read `made` for
          the new paths.
      "list_file" — the nodes of another file, read in a separate hython.
    """
    return call_json("scene_file", locals(), timeout=900.0)
