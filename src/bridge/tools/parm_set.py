"""parm_set — write parameters, press buttons, write expressions and keyframes."""
from typing import Any, Dict, List, Optional, Union

from mcp.types import ToolAnnotations

from ..connection import call_json

# A write replaces the value that was there. One undo takes it back.
ANNOTATIONS = ToolAnnotations(readOnlyHint=False, destructiveHint=True,
                              idempotentHint=False, openWorldHint=False)

PARAMS = {
    "items": "A list of dictionaries, each with the arguments of one call. An argument "
             "outside items is the default for each one.",
    "path": "The node that holds the parameter.",
    "parm": 'The parameter name, for example "tx" or "divsize".',
    "value": "value: the value to write.",
    "parameters": "value: {name: value} for several. spare: a list of controls {name, label, "
                  "type, default, min, max, strict, help, value, expression, items}. type is "
                  '"float", "int", "vector", "toggle", "string", "menu" (items: tokens, or '
                  '[token, label] pairs), "ramp" or "color_ramp" (default: a list of '
                  "[position, value]).",
    "expression": "expression: the expression text.",
    "language": 'expression: "hscript" or "python".',
    "frame": "delete_keyframe: the frame of the key.",
    "keyframes": "keyframes: a list of {frame, value}.",
    "locked": "lock: true locks the parameter, false unlocks it.",
    "src_path": "link: the node to follow.",
    "src_parm": "link: the parameter to follow.",
    "name": "snapshot, restore, diff: the record on disk.",
    "chop_path": "chop_export: the CHOP node.",
    "channel_name": "chop_export: the channel that drives the parameter.",
    "follow_reference": "Write the node at the other end of a channel reference.",
    "allow_live_cache": "value, keyframes: write 0 to Load from Disk of a File Cache, which the "
                        "house rule cache-simulations refuses. Only when the user asks: to pass "
                        "the input through, bypass the node.",
    "paths": 'snapshot: the nodes to save; "/obj/geo1/*" names every node in a network. '
             "restore, diff: only these nodes.",
}


def tool(mode: str = "value",
         items: Optional[Union[Dict[str, Any], List[Dict[str, Any]]]] = None,
         path: str = None, parm: str = None, value: Any = None,
         parameters: Union[Dict[str, Any], List[Dict[str, Any]]] = None,
         expression: str = None,
         language: str = None, frame: float = None,
         keyframes: List[Dict[str, Any]] = None, locked: bool = None,
         src_path: str = None, src_parm: str = None, name: str = None,
         chop_path: str = None,
         channel_name: str = None, follow_reference: bool = None,
         allow_live_cache: bool = None, paths: List[str] = None) -> str:
    """Write parameter values, or press a button: one write, or a list in one undo
    group.

    Houdini can accept a write that changes nothing: an expression or a key
    decides the value, the parameter is locked, another parameter disables it, or
    a range clamps it. Read `warnings` and `not_applied`: they name the cause and
    the value that the other parameter needs. A write to a channel reference is
    refused without `follow_reference`, because it changes the other node.

    mode:
      "value" — `parm` and `value`, or several in `parameters`. A menu takes its
          token, a bit-field menu a token or a list of them.
      "press" — press a button, such as Save to Disk or Reload, or run the
          callback of a menu after its write. Returns what it changed, and the
          errors of the node after it: the work of a button fails in silence.
      "expression" — set `expression` on `parm`.
      "keyframes" — set keys on `parm`.
      "delete_keyframe" — remove the key at `frame`.
      "revert" — back to the default, with no expression.
      "lock" — set `locked`.
      "link" — `parm` of `path` follows `src_parm` of `src_path`.
      "spare" — add controls. On a wrangle it also makes a parameter for each ch()
          call, above the code. Use it instead of numbers typed into VEX: the user
          tunes these. A control that exists is replaced in place.
      "chop_export" — a CHOP channel drives `parm`.
      "snapshot" — save every parameter, expression, key and bypass flag of
          `paths` on disk as the record `name`, over a record of that name.
      "restore" — put a record back. In a sweep, do it before each variant: a
          parameter that a variant does not name keeps the value of the last one.
      "diff" — how the scene differs from a record. Changes nothing.
    """
    return call_json("parm_set", locals())
