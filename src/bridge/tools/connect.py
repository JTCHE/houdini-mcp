"""connect — wire nodes, break a wire, change input order."""
from typing import Any, Dict, List, Optional, Union

from mcp.types import ToolAnnotations

from ..connection import call_json

ANNOTATIONS = ToolAnnotations(readOnlyHint=False, destructiveHint=False,
                              idempotentHint=True, openWorldHint=False)

PARAMS = {
    "items": 'connect, disconnect: a list of wires, each with the arguments of one: [{"src_path"'
             ': "/obj/geo1/grid1", "dst_path": "/obj/geo1/mountain1"}]. An argument outside '
             "items is the default for each one.",
    "src_path": "connect: the node or network dot whose output feeds the wire.",
    "dst_path": "connect: the node or network dot whose input takes the wire.",
    "dst_input_index": "connect: the input of dst_path, from 0.",
    "src_output_index": "connect: the output of src_path, from 0.",
    "path": "disconnect, reorder: the node whose inputs change.",
    "input_index": "disconnect: the input that loses its wire, from 0.",
    "input_indices": "reorder: the old input indices in their new order, for example [1, 0].",
}


def tool(mode: str = "connect",
         items: Optional[Union[Dict[str, Any], List[Dict[str, Any]]]] = None,
         src_path: str = None, dst_path: str = None, dst_input_index: int = 0,
         src_output_index: int = 0, path: str = None, input_index: int = 0,
         input_indices: List[int] = None) -> str:
    """Change how nodes feed each other: one wire, or a list in one undo group. To
    wire a node that you make now, give node_edit `input_path`.

    mode:
      "connect" — wire `src_path` into `dst_path`. It replaces a wire that is there.
      "disconnect" — take one wire away.
      "reorder" — change the order of the inputs.
    """
    return call_json("connect", locals())
