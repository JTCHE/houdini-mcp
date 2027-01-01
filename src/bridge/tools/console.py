"""console — what Houdini said, and which nodes hold errors."""
from mcp.types import ToolAnnotations

from ..connection import call_json

# A read takes the entries away, so a second call gives other entries.
ANNOTATIONS = ToolAnnotations(readOnlyHint=True, idempotentHint=False,
                              openWorldHint=False)

PARAMS = {
    "limit": "How many log entries, the newest ones.",
    "severity": '"message", "important", "warning", "error" or "fatal": only that level.',
    "source": 'Keep the entries whose source holds this text, for example "Python".',
    "node_errors": "Also report the nodes under root_path with an error or a warning.",
    "root_path": "node_errors: the network, for example /obj or /stage.",
    "node_limit": "node_errors: how many nodes.",
}


def tool(limit: int = 100, severity: str = None, source: str = None,
         node_errors: bool = True, root_path: str = "/obj",
         node_limit: int = 20) -> str:
    """Read the Houdini log and the node errors, when something did not do what you
    expected: a cook error often hides behind an empty result. A call returns
    only the log entries since the call before it.
    """
    return call_json("console", locals(), timeout=120.0)
