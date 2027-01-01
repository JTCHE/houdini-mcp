"""batch — several tool calls in one round trip, all or nothing."""
import json
import re
from typing import Any, Dict, List

from mcp.server.mcpserver import Image
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from .. import jobs
from ..connection import call, session_line
from .capture import _picture, _paths

ANNOTATIONS = ToolAnnotations(readOnlyHint=False, destructiveHint=True,
                              idempotentHint=False, openWorldHint=False)

PARAMS = {
    "operations": 'The steps, in order: {"tool": "<tool name>", "params": {...}}, any tool but '
                  'batch. Give a step "id": "name", and a later step can write "$name" or '
                  '"$name/child" for the node path that it returned.',
    "background": "Return at once with a job id for execute mode 'job'. The batch waits behind "
                  "a job that runs, and does not run when that job failed. Its pictures come "
                  "back as paths.",
}


def tool(operations: List[Dict[str, Any]], background: bool = False) -> list[Image | str]:
    """Run several tools in one call and one undo group: build a whole network in
    one round trip. Nothing can branch on a result; only a path passes on, by
    `id`.

    Every step is checked before any step runs, and a step that fails undoes the
    steps before it. The error names the step.

    Returns one result for each step, the picture of each capture step, and
    `check`: the cooked point and primitive counts of each display node that the
    batch touched, and the nodes with errors. Read it before you build on the
    result.
    """
    from . import validate

    steps, ids = [], set()
    for index, operation in enumerate(operations):
        name = operation.get("tool") or operation.get("type")
        params = {key: value for key, value in (operation.get("params") or {}).items()
                  if value is not None}
        if name == "batch":
            raise ToolError(f"Step {index}: batch cannot hold batch.")
        try:
            params = validate(name, params)
            unknown = sorted(set(_references(params)) - ids)
            if unknown:
                raise ToolError(f"it uses {', '.join('$' + key for key in unknown)}, and no "
                                f"earlier step has that id. Ids so far: "
                                f"{', '.join(sorted(ids)) or 'none'}.")
        except Exception as error:
            raise ToolError(f"Step {index} ({name}) was refused, and no step ran: "
                            f"{error}") from error
        step = {"tool": name, "params": params}
        if operation.get("id"):
            ids.add(operation["id"])
            step["id"] = operation["id"]
        steps.append(step)

    if background:
        return [jobs.start("batch", {"operations": steps})]
    report = call("batch", {"operations": steps}, timeout=600.0)
    if "error" in report:
        report["_session"] = session_line()
        raise ToolError(json.dumps(report, separators=(",", ":"), default=str))
    pictures = []
    for step, result in zip(steps, report.get("results", [])):
        if step["tool"] != "capture" or not isinstance(result, dict):
            continue
        for path in _paths(result):
            picture = _picture(path, result)
            if picture is not None:
                pictures.append(picture)
    report["_session"] = session_line()
    return pictures + [json.dumps(report, separators=(",", ":"), default=str)]


def _references(value):
    """Every "$id" that a step uses, from text that is "$id" or "$id/...". A
    Houdini variable such as $HIP is never a step id, so it is not one."""
    if isinstance(value, dict):
        for item in value.values():
            yield from _references(item)
    elif isinstance(value, list):
        for item in value:
            yield from _references(item)
    elif isinstance(value, str):
        # An expression such as `$F < ch("start")` holds more than a name.
        found = re.fullmatch(r"\$([\w-]+)(/.*)?", value)
        if found and not found.group(1).isupper():
            yield found.group(1)
