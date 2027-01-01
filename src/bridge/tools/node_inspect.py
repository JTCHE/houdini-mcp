"""node_inspect — everything about one node, or about a list of nodes."""
from typing import Any, Dict, List, Union

from mcp.types import ToolAnnotations

from ..connection import call_json

ANNOTATIONS = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)

PARAMS = {
    "paths": "One node path, or a list. A list keeps going after a node that fails, and "
             "each result names its path.",
    "mode": 'One of "info", "parms", "schema", "changed", "names", "expression", '
            '"keyframes", "code", "upstream", "explain", "material", "image", "channels", '
            '"simulation", "render_settings", "cache", "time_dependency", "validate", '
            '"layout", "readers".',
    "parm": "parms, expression, keyframes, readers: the parameter name.",
    "include_all_parms": "info: list every parameter, not only the ones that changed.",
    "object_name": "simulation: the DOP object to read.",
    "field_name": "simulation: the field of object_name to read.",
    "channel": "channels: the CHOP channel whose samples to read.",
    "start": "channels: the first sample frame.",
    "end": "channels: the last sample frame.",
    "pattern": "parms, changed: keep the parameters whose name or label holds this text or "
               'matches it as a glob. "|" separates alternatives: "time|step|cfl".',
    "has_expression": "parms: keep only the parameters that carry an expression.",
    "fields": 'parms, changed: keep only these keys of each parameter, for example '
              '["value", "expression"]. The name is always kept.',
    "frames": "Read at another frame, or at several: one frame, a list, or "
              '{"start": 1, "end": 10, "step": 2}. With time_dependency, time each node. '
              "The playbar goes back after.",
    "depth": "upstream: how many steps up to walk (20).",
    "after_parm": 'time_dependency: {"parm": "/obj/geo1/node/parm", "value": ...}. Cook, '
                  "set it, time the recook of each node under `paths`, then undo the edit.",
}


def tool(paths: Union[str, List[str]], mode: str = "info", parm: str = None,
         include_all_parms: bool = False, object_name: str = None,
         field_name: str = None, channel: str = None,
         start: float = None, end: float = None, pattern: str = None,
         has_expression: bool = False,
         frames: Union[float, List[float], Dict[str, float]] = None,
         fields: List[str] = None, depth: int = None,
         after_parm: Dict[str, Any] = None) -> str:
    """Read one node, or a list of nodes, without changing anything.

    Use it before you write: to confirm a parameter name, to see whether a
    parameter carries an expression, and to read what a node reports after a
    cook.

    Do not use it to list a network: scene_overview does that.

    mode:
        "info"            — type, inputs, outputs, flags, changed parameters.
        "parms"           — every parameter, or one parameter when you give
                            `parm`. The result says whether the value comes
                            from an expression.
        "schema"          — the parameter templates: types, ranges, menus.
                            Read this before you write a menu parameter.
        "changed"         — only the parameters that a person set: not at the
                            default, or with an expression or keys. Folders,
                            labels, buttons and hidden fields are left out, and
                            a ramp is one entry with its keys.
        "names"           — the names of the parameters, and nothing else. Read
                            this first when you do not know the name to write.
        "expression"      — the expression on `parm`, and its language.
        "keyframes"       — the keys on `parm`.
        "code"            — the VEX snippet in a wrangle node.
        "upstream"        — what this node cooks from: each node up to
                            `depth` steps, through wires and through
                            parameters that name a node (Object Merge),
                            with its flags. A node read by several branches
                            comes once. A cache node adds Load From Disk,
                            the version, the file at this frame and
                            whether it exists.
        "explain"         — a short account of what the node does here.
        "material"        — the shader parameters of a material node.
        "image"           — the COP node: resolution, planes, data type.
        "channels"        — CHOP channels. `channel`, `start` and `end` read
                            the samples of one channel.
        "simulation"      — the DOP network. `object_name` reads one object,
                            with `field_name` one field of it.
        "render_settings" — the parameters of a ROP node.
        "cache"           — the file cache state of a node.
        "time_dependency" — which nodes under this one cook again on every
                            frame, and what makes each one do it. With
                            `frames` it times each one and sorts by the time.
                            `after_parm` adds the recook that one parameter
                            edit causes, node by node, and undoes the edit.
        "validate"        — the names in the parameters of the node that name
                            nothing: a group, an attribute or a volume that the
                            input geometry does not hold. That is the failure
                            that gives a wrong result with no error.
        "layout"          — for a network: each node that sits above its input,
                            each pair of nodes where one name covers the
                            other, wires behind nodes, a box title that is cut
                            off, a node in a box it is not part of. With the
                            house rule clean-networks also: node comments, box
                            titles that are sentences, a box in a box, a Null
                            OUT_ display node with no Output.
                            Fit: a node off the column of its neighbours or
                            beside the column of its chain, a node in a box
                            that no node it is wired to is in, a wire that
                            runs more than two rows down its column with no
                            dots, and dots on the name side of a column.
                            Every write reports the faults it caused; this
                            reads the whole network.
        "readers"         — the parameters that read `parm` through a channel
                            reference or an expression: what else a write to
                            it changes.

    A solver has hundreds of parameters: give pattern or fields.

    Returns JSON. A cook error comes back in the result: an empty geometry with
    no error line means the node cooked and made nothing.
    """
    return call_json("node_inspect", {
        "paths": paths, "mode": mode, "parm": parm,
        "include_all_parms": include_all_parms, "object_name": object_name,
        "field_name": field_name, "channel": channel, "start": start, "end": end,
        "pattern": pattern, "has_expression": has_expression, "frames": frames,
        "fields": fields, "depth": depth, "after_parm": after_parm,
    })
