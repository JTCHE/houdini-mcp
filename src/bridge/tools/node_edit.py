"""node_edit — make, name, move, flag and delete nodes."""
from typing import Any, Dict, List, Optional, Union

from mcp.types import ToolAnnotations

from ..connection import call_json

ANNOTATIONS = ToolAnnotations(readOnlyHint=False, destructiveHint=True,
                              idempotentHint=False, openWorldHint=False)

PARAMS = {
    "items": "A list of dictionaries, each with the arguments of one call. An argument "
             "outside items is the default for each one.",
    "path": "The node to change, or the network for layout and split. insert: a node that "
            "exists, in place of node_type. material_builder: a shader to move into the new "
            "builder, with its upstream nodes. wrangle: the wrangle to write into.",
    "parent_path": "create, wrangle, note, material_builder: the network that gets the node.",
    "node_type": "create, insert: the node type.",
    "name": "create, insert, wrangle, material_builder: the name; without it, the name that "
            "Houdini gives. take: the new take.",
    "position": "move, note: [x, y] on the canvas. create: leave it out, the node places "
                "itself.",
    "parameters": "create, insert: {name: value} to set on the new node.",
    "destination_path": "copy, move: the network that gets the nodes.",
    "new_name": "rename: the new name.",
    "display": "flags: the display flag.",
    "render": "flags: the render flag, which is not the display flag.",
    "bypass": "flags: the bypass flag.",
    "color": "color, note, box: [r, g, b] from 0 to 1.",
    "code": "wrangle: the VEX snippet.",
    "material_type": 'material_builder: "karma" (default) or "materialx".',
    "material_path": "assign_material: the material.",
    "take_name": "take: the take to make current.",
    "input_path": "create, wrangle: the node to wire into input 0. insert: the node whose "
                  "output wires get the new node.",
    "reader": "insert: only the wires into this node. place_chain: the node that the chain "
              "feeds.",
    "input_index": "place_chain: the input of reader.",
    "stages": 'split: {"stage name": ["node", ...]}.',
    "code_file": "wrangle: read the VEX from this file.",
    "replace": 'wrangle: edit the snippet, a list of {"old": ..., "new": ...}. Each old must '
               "appear exactly once.",
    "paths": "copy, delete, layout, box: the nodes. place_chain: the chain, in order.",
    "force": "delete: also delete a node that still feeds a node that stays.",
    "suffix": "copy: text added to each name.",
    "names": "copy: {source path or name: new name}.",
    "text": "note: the text. box: the title, one to three words.",
}


def tool(mode: str = "create",
         items: Optional[Union[Dict[str, Any], List[Dict[str, Any]]]] = None,
         path: str = None, parent_path: str = None, node_type: str = None,
         name: str = None, position: List[float] = None,
         parameters: Dict[str, Any] = None, destination_path: str = None,
         new_name: str = None, display: bool = None, render: bool = None,
         bypass: bool = None, color: List[float] = None, code: str = None,
         material_type: str = None, material_path: str = None,
         take_name: str = None, input_path: str = None,
         code_file: str = None, replace: List[Dict[str, str]] = None,
         paths: List[str] = None, suffix: str = None,
         names: Dict[str, str] = None, text: str = None, force: bool = None,
         reader: str = None, input_index: int = None,
         stages: Dict[str, List[str]] = None) -> str:
    """Change the nodes in a network: one item, or a list in one undo group.

    Do not compute positions. A network that you build is always in the standard
    layout: the chain into its main result is one line on the left, and all that
    feeds it stands to its right. After each call it is laid out again
    (`laid_out_again`). In a network that the user placed by hand, a new node goes
    next to its input, and the others only move to make room. Each result gives
    first the `layout_problems` that the call caused.

    mode:
      "create" — a node in any kind of network. `also_made` names the nodes that
          the creation script of the type made next to it.
      "delete" — nodes, dots, sticky notes or network boxes.
      "copy" — a set of nodes with the wires between them; a wire from outside
          the set stays. `copies` maps each source to its copy.
      "move" — to another network, or to a position on the canvas.
      "rename" — give `new_name`.
      "flags" — display, render, bypass.
      "color" — the color of a node.
      "layout" — put the network `path`, or only `paths`, in the standard layout.
          Do it to a network of the user only when they ask: it moves every node.
          `rewired` names the nodes that got or lost a dot: they cook again.
      "insert" — put a node on every wire from `input_path` into `reader`, or into
          every reader.
      "place_chain" — wire `paths` into an input of `reader` and place them as a
          side chain. Wire a side result into the node that reads it, not through
          the pass-through ports of a chain.
      "split" — move nodes of a SOP network into one subnet for each stage, joined
          by OUT_ Nulls and Object Merges. It rewrites the node paths in
          parameters, expressions and VEX, and lists those it could not resolve.
      "wrangle" — make a wrangle in `parent_path`, or change the VEX of `path`. A
          Gas Field Wrangle writes only the fields that its `exportlist` names.
      "material_builder" — a material builder with the default shaders, or around
          the shader `path`, whose name it takes.
      "assign_material" — to an object or a Material SOP.
      "take" — make a take, or make one current.
      "current_network" — the network that the editor shows.
      "note" — a sticky note. Put notes here, never in a node comment.
      "box" — a network box around nodes.

    Use the path in the result from then on: Houdini adds a number to a name
    that is in use.
    """
    return call_json("node_edit", locals())
