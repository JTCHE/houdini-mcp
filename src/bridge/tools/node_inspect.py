"""node_inspect — everything about one node, or about a list of nodes."""
from typing import Any, Dict, List, Union

from mcp.types import ToolAnnotations

from ..connection import call_json

ANNOTATIONS = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)

PARAMS = {
    "paths": "One node path, or a list. A node that fails does not stop a list.",
    "parm": "parms, expression, keyframes, readers: the parameter name.",
    "include_all_parms": "info: list every parameter, not only the ones that changed.",
    "object_name": "simulation: read this DOP object.",
    "field_name": "simulation: read this field of object_name.",
    "channel": "channels: read the samples of this channel.",
    "start": "channels: the first sample frame.",
    "end": "channels: the last sample frame.",
    "pattern": "parms, changed: keep the parameters whose name or label holds this text or "
               'matches it as a glob. "|" separates alternatives: "time|step|cfl".',
    "has_expression": "parms: keep only the parameters that carry an expression.",
    "fields": 'parms, changed: keep only these keys of each parameter, for example '
              '["value", "expression"].',
    "frames": 'One frame, a list, or {"start": 1, "end": 10, "step": 2}: one answer for each. '
              "With time_dependency, time each node. The playbar does not move.",
    "depth": "upstream: how many steps up to walk (20).",
    "after_parm": 'time_dependency: {"parm": "/obj/geo1/node/parm", "value": ...}. Set it, '
                  "time the recook of each node under `paths`, then undo the edit.",
}


def tool(paths: Union[str, List[str]], mode: str = "info", parm: str = None,
         include_all_parms: bool = False, object_name: str = None,
         field_name: str = None, channel: str = None,
         start: float = None, end: float = None, pattern: str = None,
         has_expression: bool = False,
         frames: Union[float, List[float], Dict[str, float]] = None,
         fields: List[str] = None, depth: int = None,
         after_parm: Dict[str, Any] = None) -> str:
    """Read one node, or a list of nodes, without changing anything. Use it before
    you write, to confirm a parameter name and what decides its value.

    mode:
      "info" — type, inputs, outputs, flags, changed parameters.
      "parms" — every parameter, or `parm`. A solver has hundreds: give `pattern`
          or `fields`.
      "schema" — the types, ranges and menu tokens of the parameters.
      "changed" — only the parameters that a person set.
      "names" — only the names of the parameters.
      "expression" — the expression on `parm`, and its language.
      "keyframes" — the keys on `parm`.
      "code" — the VEX of a wrangle.
      "upstream" — each node that this one cooks from, through wires and through
          parameters that name a node (Object Merge). A cache adds Load from Disk,
          its version, and whether its file exists.
      "explain" — a short account of what the node does here.
      "channels" — CHOP channels.
      "simulation" — the DOP network, one object, or one field.
      "cache" — the file cache state of a node.
      "time_dependency" — which nodes under this one cook again on every frame,
          and why.
      "validate" — the groups, attributes and volumes that the parameters name
          and the input does not hold: a wrong result with no error.
      "layout" — every layout fault of a network, and if it is in the standard
          layout. Each write reports only the faults that it caused.
      "readers" — the parameters that read `parm`: what else a write changes.
    """
    return call_json("node_inspect", locals())
