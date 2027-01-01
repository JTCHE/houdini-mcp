"""pdg — TOP networks and their work items."""
from mcp.types import ToolAnnotations

from ..connection import call_json

# dirty_all removes the outputs on disk.
ANNOTATIONS = ToolAnnotations(readOnlyHint=False, destructiveHint=True,
                              idempotentHint=False, openWorldHint=False)

PARAMS = {
    "path": "The TOP network or the TOP node.",
    "state": 'workitems: keep the items in this state, for example "failed" or "cooked".',
    "dirty_all": "dirty: also remove the outputs of the node on disk.",
    "overwrite": "cook: let the tasks replace cache files that are on disk. Only when the "
                 "user asked for it.",
}


def tool(path: str, mode: str = "status", state: str = None,
         dirty_all: bool = False, overwrite: bool = False) -> str:
    """Cook a TOP network, and read what its work items did.

    mode:
      "status" — the counts for each state, and whether a cook runs now.
      "workitems" — the items. A failed one holds its command and log path.
      "cook" — start the cook and return at once. Follow it with "status".
      "dirty" — mark the node dirty.
      "cancel" — stop the cook.
    """
    return call_json("pdg", locals(), timeout=300.0)
