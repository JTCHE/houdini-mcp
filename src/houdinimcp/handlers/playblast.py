"""A playblast of one SOP node through a camera, with no change to the scene.

An OpenGL ROP draws only /obj objects or a whole LOP stage. A separate hython
opens the saved .hip file, makes an object that merges the SOP and an OpenGL
ROP that draws only that object, renders the range and writes the movie. It
never saves, so the .hip file keeps none of it.
"""
import hou

from . import child, rendering, viewport


def start(path, camera=None, rop=None, frame_range=None, resolution=None, output_path=None,
          movie=None, fps=None, backdrop=None, background=False):
    """Start the playblast in a separate hython. Without `background`, a
    generator that returns the result of run()."""
    if not isinstance(hou.node(path), hou.SopNode):
        raise ValueError(f"{path} is not a SOP node. The playblast draws SOP geometry.")
    if rop is not None and (hou.node(rop) is None or hou.node(rop).type().name() != "opengl"):
        raise ValueError(f"{rop} is not an OpenGL ROP.")
    if camera is None and rop is None:
        raise ValueError("Give camera, or rop: an OpenGL ROP whose camera, lights and size "
                         "the playblast uses. scene_overview mode 'cameras' lists the cameras.")
    hip, warning = child.saved_hip(allow_unsaved=True)
    arguments = {"path": path, "camera": camera, "rop": rop, "frame_range": frame_range,
                 "resolution": resolution, "output_path": output_path,
                 "movie": movie or viewport.new_file("mcp_playblast", ".mp4"), "fps": fps,
                 "backdrop": backdrop}
    process, log = child.start("playblast", "run", arguments, "playblast", hip)
    if background:
        return {"path": path, "background": True, "pid": process.pid, "log": log,
                "movie": arguments["movie"], "hip": hip,
                **({"warnings": [warning]} if warning else {}),
                "note": f"A separate hython makes the playblast. Its log ends with a line that "
                        f"starts '{child.RESULT_MARK}'."}
    return _finished(process, log, hip, warning)


def _finished(process, log, hip, warning):
    report = yield from child.result(process, log)
    report["hip"] = hip
    if warning:
        report.setdefault("warnings", []).append(warning)
    return report


def run(path, camera=None, rop=None, frame_range=None, resolution=None, output_path=None,
        movie=None, fps=None, backdrop=None):
    """In the separate hython: render the SOP at `path` and return the movie,
    the seconds per frame, and the point and primitive counts of the SOP at
    the first frame."""
    sop = hou.node(path)
    bridge = hou.node("/obj").createNode("geo", "mcp_playblast")
    bridge.createNode("object_merge").parm("objpath1").set(sop.path())
    if rop:
        node = hou.node(rop)
    else:
        node = hou.node("/out").createNode("opengl", "mcp_playblast")
        if not any(one.type().name().startswith("hlight") for one in hou.node("/obj").children()):
            # The headlight lights a volume flat; only an /obj light gives it a direction.
            light = hou.node("/obj").createNode("hlight", "mcp_playblast_light")
            light.parm("light_type").set("distant")
            light.parmTuple("r").set((-45, -45, 0))
    node.parm("vobjects").set(bridge.path())
    node.parm("forceobjects").set(bridge.path())
    if resolution:
        node.parm("tres").set(True)
        node.parmTuple("res").set(tuple(int(value) for value in resolution))
    frames = rendering.frames_of(node, frame_range)
    geometry = sop.geometryAtFrame(frames[0])
    counts = {"points": geometry.intrinsicValue("pointcount"),
              "primitives": geometry.intrinsicValue("primitivecount")}
    report = rendering.start_render(
        node.path(), [frames[0], frames[-1]],
        output_path or viewport.new_file("mcp_playblast", ".$F4.png"), movie=movie, fps=fps,
        backdrop=backdrop, camera=camera)
    report.update({"sop": sop.path(), "counts_at_first_frame": counts})
    warnings = report.setdefault("warnings", [])
    if not counts["points"] and not counts["primitives"]:
        warnings.append(f"{sop.path()} has no point and no primitive at frame "
                        f"{frames[0]:g}: the playblast shows nothing of it.")
    if geometry.countPrimType(hou.primType.Volume) or \
            geometry.countPrimType(hou.primType.VDB):
        warnings.append("A volume is in view. The OpenGL ROP draws volumes with noise that "
                        "changes between two renders of one frame, so do not compare frames "
                        "of two renders. An 8-bit PNG also keeps few levels of a faint "
                        "volume: give output_path with .exr for float frames.")
    if not warnings:
        report.pop("warnings")
    return report
