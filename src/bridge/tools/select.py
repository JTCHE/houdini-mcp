"""select — which nodes are selected."""
from typing import List, Union

from mcp.types import ToolAnnotations

from ..connection import call_json

ANNOTATIONS = ToolAnnotations(readOnlyHint=False, destructiveHint=False,
                              idempotentHint=True, openWorldHint=False)

PARAMS = {
    "paths": "Leave it out to read the selection. One path or a list replaces it, an empty "
             "list clears it.",
}


def tool(paths: Union[str, List[str]] = None) -> str:
    """Read the node selection, or set it: see what the person works on before you
    change the scene, and show them your result when you are done.
    """
    return call_json("select", locals())
