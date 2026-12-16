"""scene_overview — the lists that say what is in the scene."""
from mcp.types import ToolAnnotations

from ..connection import call_json

ANNOTATIONS = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)

PARAMS = {
    "mode": 'One of "scene", "network", "children", "search", "node_types", "errors", '
            '"materials", "lights", "takes", "caches", "render_nodes", "cameras", "viewports", "changes".',
    "path": 'A node path such as "/obj" or "/obj/geo1": the network to list or to search.',
    "pattern": "search, network, node_types: keep the names that match, with no case. * "
               'and ? are wildcards, a text with no wildcard matches a part of the name, '
               'and "|" separates alternatives, for example "*retarget*|*ik*".',
    "node_type": 'search, network: keep the nodes of this type, for example "null".',
    "compact": "network: return only the wires, one line each.",
    "category": 'node_types: the context, for example "Sop", "Object", "Lop" or "Driver".',
    "recursive": "children: also list the children of the children.",
}


def tool(mode: str = "scene", path: str = None, pattern: str = None,
         node_type: str = None, category: str = None, recursive: bool = False,
         compact: bool = False) -> str:
    """List what the scene holds. Start here, before you touch a node.

    Use it to find a node path, to see the shape of a network, or to learn
    which node types this Houdini has.

    Do not use it to read one node in detail: node_inspect does that. Do not
    use it to read geometry: geometry_inspect does that.

    mode:
        "scene"        — file, frame range, counts, and the top of the tree.
        "network"      — the children of one network by name, with their
                         wires, flags and dots. Each input names the dot it
                         comes through, then the node behind the dot.
                         `pattern` and `node_type` keep some nodes;
                         compact=True gives only the wires.
        "children"     — the children of `path`. recursive=True walks down.
        "search"       — nodes whose name matches `pattern`, at any depth
                         under `path`, outside locked assets. node_type
                         filters by type name.
        "node_types"   — the node types this Houdini has, for one `category`
                         such as "Sop", "Object", "Lop", "Driver". `pattern`
                         keeps the names or labels that match.
        "errors"       — every node under `path` that has a cook error.
        "materials"    — the materials in `path` (default /mat) and the types.
        "lights"       — the lights on the USD stage of the LOP node `path`.
        "takes"        — the takes, and which take is current.
        "caches"       — file caches under `path` and their state on disk.
        "render_nodes" — the ROP nodes in /out.
        "cameras"      — the cameras that the viewport camera menu shows: OBJ
                         cameras and the camera prims of each LOP network,
                         with the focal length and aperture in mm, the aspect
                         ratio, the resolution, and `used_by`: the ROPs,
                         render settings and render products that use one.
                         Its `camera` value is what render takes.
        "viewports"    — the panes, and what the scene viewer shows: network,
                         camera (a node or a USD camera prim), renderer,
                         shading, the 2D pan and zoom as window_offset
                         and window_size, and the OCIO display and view as
                         view_transform. No call sets the 2D window: in
                         Houdini 22 a set drops the camera link.
        "changes"      — what the user changed in the network `path` since
                         your last call: nodes added, deleted, renamed or
                         moved, wires, flags and parameter values. Your own
                         changes are not listed. The first call starts to
                         watch the network; call it at the start of each
                         turn, before you change anything there.

    Returns JSON. A path that does not exist comes back as an error, not as an
    empty list.
    """
    return call_json("scene_overview", {
        "mode": mode, "path": path, "pattern": pattern,
        "node_type": node_type, "category": category, "recursive": recursive,
        "compact": compact,
    })
