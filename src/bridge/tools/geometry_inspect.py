"""geometry_inspect — what a node cooked: points, prims, attributes, volumes."""
from typing import Any, Dict, List, Union

from mcp.types import ToolAnnotations

from ..connection import call_json

# The scene does not change. Only "export" writes, and only the file at `file`.
ANNOTATIONS = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True,
                              openWorldHint=False)

PARAMS = {
    "path": "The SOP or COP node, or a list. A node that fails does not stop a list.",
    "start": "points, prims, attrib: the first element. Page with it.",
    "count": "points, prims: how many elements. A large read is slow.",
    "attribs": 'points: the attributes to return, for example ["P", "Cd"]. changes: the '
               "attributes to follow.",
    "attrib_name": "attrib, try, pattern_motion: the attribute.",
    "attrib_class": 'attrib, try: "point", "prim", "vertex" or "detail".',
    "group_name": "group_members: the group.",
    "group_type": 'groups, group_members: "point", "prim", "vertex" or "edge".',
    "prim_index": "intrinsics: the primitive.",
    "position": "nearest: [x, y, z].",
    "plane_name": "image: the COP plane.",
    "format": 'export: the file type, for example "obj" or "bgeo".',
    "file": "export: the file to write. A file that is there is overwritten.",
    "output": "The output of the node, 0 by default. A KineFX import has the mesh on 0, the "
              "rest skeleton on 1, the animated skeleton on 2.",
    "frames": 'One frame, a list, or {"start": 1001, "end": 1010, "step": 2}: one answer for '
              "each. The playbar does not move.",
    "unique": "attrib, try: return each value that occurs and its count, to find the pieces "
              "of a geometry.",
    "against": "compare, distance, stretch, inside, crossings: the other node. "
               "volume_compare: the field that makes the bands. volume_stats: a volume shader "
               "or its material. fingerprint: the name of a saved one.",
    "match_attrib": "compare: the attribute that pairs the points.",
    "pattern": 'skeleton: the joint names to keep. * is a wildcard, "|" separates names.',
    "name": "volume_stats, volume_voxels, volume_compare: the field. fingerprint: save the "
            "result under this name.",
    "names": "volume_sample: the fields.",
    "positions": "volume_sample: a list of [x, y, z].",
    "from_node": "volume_sample: read at the points of this node. volume_compare: the node "
                 "that holds `against`, when `path` does not.",
    "steps": 'try: a list of {"node_type": ..., "parameters": {...}}.',
    "along": 'pattern_motion: a point float attribute that holds a place, such as "curveu", '
             "or a direction [x, y, z].",
    "bins": "volume_stats, volume_sample, volume_compare, distance: a count of equal bands, or "
            "a list of band edges. pattern_motion: the count of bands (200).",
    "limit": "attrib: how many values (10). volume_voxels: thin the array past this count. "
             "volume_sample: return the values up to this count (1000). stretch: how many of "
             "the worst edges (10).",
    "reduce": 'volume_voxels: "sum", "mean", "max", "min", or the sum along an axis: '
              '"project_x", "project_y", "project_z".',
    "threshold": "volume_stats, volume_sample: count the voxels on each side of it. stretch: "
                 "the growth to count (0.1). inside, distance: the distance past which a point "
                 "counts. changes: the ratio of change that is a jump (0.2).",
    "renamed": 'fingerprint: {"old path": "new path"} of the nodes that moved.',
    "split_by": 'crossings: a prim attribute, such as "name", whose values are the parts.',
}


def tool(path: Union[str, List[str]], mode: str = "summary", start: int = 0, count: int = 100,
         attribs: List[str] = None, attrib_name: str = None,
         attrib_class: str = "point", group_name: str = None,
         group_type: str = "point", prim_index: int = 0,
         position: List[float] = None, plane_name: str = "C",
         format: str = "obj", file: str = None, output: Union[int, str] = None,
         frames: Union[float, List[float], Dict[str, float]] = None,
         unique: bool = False, against: str = None, match_attrib: str = "name",
         pattern: str = None, name: str = None, names: List[str] = None,
         positions: List[List[float]] = None, from_node: str = None,
         steps: List[Dict[str, Any]] = None, bins: Union[int, List[float]] = None, limit: int = None,
         reduce: str = None, threshold: float = None, renamed: Dict[str, str] = None,
         split_by: str = None, along: Union[str, List[float]] = None) -> str:
    """Read the geometry that a node produces. This cooks the node. Use it to
    confirm that a node made what you expected.

    mode:
      "summary" — counts, attributes, groups, volumes, bounds. Start here. An
          empty result carries the errors and the warnings of the node.
      "points" — `count` points from `start`.
      "prims" — `count` primitives from `start`.
      "attrib" — one attribute: min, max and mean of each component over every
          element, and some values.
      "groups" — the groups of `group_type`.
      "group_members" — the members of one group.
      "bbox" — the bounding box.
      "intrinsics" — the intrinsic values of one primitive.
      "nearest" — the point nearest to `position`.
      "skeleton" — a KineFX skeleton: each joint, its parent and its transform.
          Give `output`.
      "compare" — the difference from the node `against`, to prove that a new
          node gives the result of the node it replaces.
      "try" — run `steps` on the geometry as verbs, to learn what a node would
          make. Nothing changes in the scene.
      "volume_stats" — each volume or VDB: resolution, voxel size, extremes,
          mean, sum, percentiles, the world box over `threshold`. With a shader
          as `against`, it warns when voxels are past the source range of a ramp:
          they all get one value. Run it before a render.
      "volume_voxels" — one field as an array [z][y][x], or one answer with
          `reduce`.
      "volume_sample" — fields at `positions` or at the points of `from_node`:
          min, max, mean, percentiles, histogram.
      "volume_compare" — how much of the field `name` sits in each band of the
          field `against`: how much smoke is inside the collider.
      "image" — a COP node: resolution, planes, and one plane.
      "volume" — the VDB grids in a COP node.
      "export" — write the geometry to `file`. No other mode writes a file.
      "fingerprint" — counts, bounds and hashes for each node and frame. Save it
          with `name`; after a refactor, call it with `against` and read
          `compare`.
      "stretch" — how much each edge grew against the rest mesh `against`, and
          where.
      "inside" — the points inside the closed mesh `against`: count, depth,
          places. Run it before a cloth sim.
      "crossings" — where the surfaces cross themselves or `against`, counted for
          each pair of parts.
      "distance" — the distance from each point to the surface of `against`, and
          the points past `threshold`.
      "changes" — a table over `frames`: counts, box, and `attribs`. `jumps` lists
          the pops, the flicker and the hard stops. Use step 1.
      "pattern_motion" — how far the pattern of an attribute slides through the
          points per frame, over `frames`. Check an animated noise offset with
          it: a picture does not show a small shift.
    """
    return call_json("geometry_inspect", locals(), timeout=300.0)
