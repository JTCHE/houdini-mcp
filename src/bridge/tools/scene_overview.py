"""scene_overview — the lists that say what is in the scene."""
from mcp.types import ToolAnnotations

from ..connection import call_json

ANNOTATIONS = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)

PARAMS = {
    "path": 'The network to list or to search, such as "/obj/geo1".',
    "pattern": "search, network, node_types: keep the names that match, with no case. * and ? "
               "are wildcards, a text with none matches a part of the name, and "
               '"|" separates alternatives: "*retarget*|*ik*".',
    "node_type": "search, network: keep the nodes of this type.",
    "compact": "network: return only the wires, one line each.",
    "category": 'node_types: "Sop", "Object", "Lop", "Driver" or another context.',
    "recursive": "children: also list the children of the children.",
}


def tool(mode: str = "scene", path: str = None, pattern: str = None,
         node_type: str = None, category: str = None, recursive: bool = False,
         compact: bool = False) -> str:
    """List what the scene holds. Start here, before you touch a node.

    mode:
      "scene" — file, frame range, counts, and the top of the tree.
      "network" — the children of a network with their wires, flags and dots.
      "children" — the children of `path`.
      "search" — nodes by name, at any depth under `path`, outside locked assets.
      "node_types" — the node types that this Houdini has.
      "errors" — every node under `path` that has a cook error.
      "materials" — the materials in `path` (default /mat).
      "takes" — the takes, and which one is current.
      "caches" — the file caches under `path` and their state on disk.
      "render_nodes" — the ROP nodes in /out.
      "cameras" — the OBJ cameras and the USD camera prims, with lens, resolution,
          and the ROPs that use each one. render takes the `camera` value.
      "viewports" — the panes, and what the scene viewer shows: network, camera,
          renderer, shading, 2D pan and zoom, OCIO display and view.
      "changes" — what the user changed in the network `path` since your last call.
          The first call starts to watch it. Call it at the start of each turn,
          before you change anything there.
    """
    return call_json("scene_overview", locals())
