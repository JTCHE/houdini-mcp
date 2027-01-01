"""stage_inspect — the USD stage that a LOP node makes."""
from typing import Any, Dict, List, Union

from mcp.types import ToolAnnotations

from ..connection import call_json

ANNOTATIONS = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)

PARAMS = {
    "path": "The LOP node whose stage to read.",
    "prim_path": "prim, attribute, composition, variants, stats, transform: the prim, for "
                 'example "/world/geo/rock".',
    "pattern": "search: the prim path to match, with * as a wildcard.",
    "type_name": 'search: keep the prims of this type, for example "Mesh" or "SphereLight".',
    "attr_name": 'attribute: the attribute, for example "points".',
    "root_prim": "prims: where the tree starts.",
    "max_depth": "prims: how many levels.",
    "layer_index": "layer: which layer of the stack, from 0 (the strongest).",
    "count": "modified: how many prims.",
    "include_attrs": "prim: also return its attributes.",
    "frames": 'One frame, a list, or {"start": 1, "end": 10, "step": 2}: one answer for each. '
              "The playbar does not move.",
    "after_parm": 'profile: {"parm": "/stage/node/parm", "value": ...}. Set it, time the '
                  "recook of each node, then undo the edit.",
}


def tool(path: str, mode: str = "stage", prim_path: str = None, pattern: str = None,
         type_name: str = None, attr_name: str = None, root_prim: str = "/",
         max_depth: int = 3, layer_index: int = 0, count: int = 10,
         include_attrs: bool = False,
         frames: Union[float, List[float], Dict[str, float]] = None,
         after_parm: Dict[str, Any] = None) -> str:
    """Read the USD stage at a LOP node. This cooks the node.

    mode:
      "stage" — prim count, layers, the default prim.
      "prims" — the prim tree.
      "prim" — one prim.
      "search" — prims by path and type.
      "layer" — the layer stack, and one layer.
      "attribute" — the value of an attribute.
      "composition" — where the opinions on a prim come from, strongest first, with
          the node that wrote each, its references and payloads.
      "variants" — the variant sets and the selection.
      "stats" — counts under a prim.
      "modified" — the prims that this node changed.
      "lights" — the lights on the stage.
      "transform" — where a prim is in the world, composed through every parent.
      "profile" — each LOP up to `path`, slowest first: cook time and the prims it
          adds. It finds what makes an export or a render start slow, and with
          `after_parm` what freezes the viewport after an edit.
    """
    return call_json("stage_inspect", locals(), timeout=180.0)
