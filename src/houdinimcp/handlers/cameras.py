"""The cameras of the scene, as the viewport camera menu shows them: OBJ
camera nodes and the camera prims of each LOP network. A LOP camera is named
"<LOP node>:<prim path>", and an OpenGL ROP sees it through a LOP Import
Camera in /obj."""
import hou


def _rops_by_camera():
    """{camera path: [ROP paths]} for the ROPs in /out."""
    used = {}
    for rop in hou.node("/out").allSubChildren():
        parm = rop.parm("camera")
        if parm is not None and parm.evalAsString():
            target = rop.node(parm.evalAsString())
            if target is not None:
                used.setdefault(target.path(), []).append(rop.path())
    return used


def _object_cameras():
    used = _rops_by_camera()
    found = []
    for node_type in hou.objNodeTypeCategory().nodeTypes().values():
        for node in node_type.instances():
            if node.parm("focal") is None or node.parm("resx") is None:
                continue
            width, height = node.evalParm("resx"), node.evalParm("resy")
            aspect = width * node.evalParm("aspect") / height
            aperture = node.evalParm("aperture")
            entry = {"camera": node.path(), "kind": "obj", "type": node.type().name(),
                     "focal": round(node.evalParm("focal"), 4),
                     "aperture": [round(aperture, 4), round(aperture / aspect, 4)],
                     "aspect": round(aspect, 4), "resolution": [width, height]}
            if node.path() in used:
                entry["used_by"] = used[node.path()]
            found.append(entry)
    return found


def _lop_networks():
    networks = [hou.node("/stage")] if hou.node("/stage") else []
    for category in hou.nodeTypeCategories().values():
        node_type = category.nodeType("lopnet")
        networks += list(node_type.instances()) if node_type else []
    return [network for network in networks if network.displayNode() is not None]


def _settings_by_camera(stage):
    """{camera prim path: [(settings or product path, resolution)]}."""
    from pxr import UsdRender
    used = {}
    for prim in stage.Traverse():
        if prim.IsA(UsdRender.Settings):
            settings = UsdRender.Settings(prim)
            resolution = list(settings.GetResolutionAttr().Get() or [])
            for target in settings.GetCameraRel().GetTargets():
                used.setdefault(str(target), []).append((str(prim.GetPath()), resolution))
            for product_path in settings.GetProductsRel().GetTargets():
                product = UsdRender.Product(stage.GetPrimAtPath(product_path))
                if not product:
                    continue
                own = product.GetResolutionAttr()
                for target in product.GetCameraRel().GetTargets():
                    used.setdefault(str(target), []).append(
                        (str(product_path),
                         list(own.Get()) if own.HasAuthoredValue() else resolution))
    return used


def _maker(lop, prim_path):
    """The LOP node upstream of `lop` that first wrote the prim, or None."""
    writers = [node for node in (lop,) + lop.inputAncestors()
               if prim_path in [str(one) for one in node.lastModifiedPrims()]]
    first = [node for node in writers
             if not any(other in node.inputAncestors() for other in writers)]
    return first[0].path() if first else None


def _lop_cameras():
    from pxr import UsdGeom
    found = []
    for network in _lop_networks():
        lop = network.displayNode()
        stage = lop.stage()
        if stage is None:
            continue
        # USD keeps the aperture and the focal length in tenths of a scene unit.
        millimetres = UsdGeom.GetStageMetersPerUnit(stage) * 100.0
        used = _settings_by_camera(stage)
        for prim in stage.Traverse():
            if not prim.IsA(UsdGeom.Camera):
                continue
            camera = UsdGeom.Camera(prim)
            horizontal = camera.GetHorizontalApertureAttr().Get() * millimetres
            vertical = camera.GetVerticalApertureAttr().Get() * millimetres
            path = str(prim.GetPath())
            entry = {"camera": f"{lop.path()}:{path}", "kind": "lop", "lop": lop.path(),
                     "prim": path, "made_by": _maker(lop, path),
                     "focal": round(camera.GetFocalLengthAttr().Get() * millimetres, 4),
                     "aperture": [round(horizontal, 4), round(vertical, 4)],
                     "aspect": round(horizontal / vertical, 4) if vertical else None}
            if path in used:
                entry["used_by"] = [user for user, _resolution in used[path]]
                entry["resolution"] = used[path][0][1]
            found.append(entry)
    return found


def list_cameras():
    """Every OBJ camera and every camera prim of the displayed LOP node of
    each LOP network. `camera` is the value that render takes."""
    found = _object_cameras() + _lop_cameras()
    return {"count": len(found), "cameras": found}


def _lop_camera(text):
    """(LOP node, camera prim path) from "<LOP node>:<prim>" or a LOP node
    that makes one camera."""
    from pxr import UsdGeom
    node_path, _colon, prim_path = text.partition(":")
    lop = hou.node(node_path)
    if not isinstance(lop, hou.LopNode):
        raise ValueError(f"Camera not found: {text}. Give an OBJ camera, or a LOP camera as "
                         f"'<LOP node>:<prim path>'. scene_overview mode 'cameras' lists them.")
    if prim_path:
        return lop, prim_path
    stage = lop.stage()
    made = [str(path) for path in lop.lastModifiedPrims()
            if stage.GetPrimAtPath(path).IsA(UsdGeom.Camera)]
    every = [str(prim.GetPath()) for prim in stage.Traverse() if prim.IsA(UsdGeom.Camera)]
    choices = made or every
    if len(choices) != 1:
        raise ValueError(f"{lop.path()} has {len(choices)} camera prims: "
                         f"{[f'{lop.path()}:{one}' for one in choices]}. Name one.")
    return lop, choices[0]


def object_for(camera):
    """(OBJ camera node, node made for it or None). A LOP camera gets a new
    LOP Import Camera in /obj, which the caller deletes after use."""
    node = hou.node(camera)
    if isinstance(node, hou.ObjNode) and node.parm("focal") is not None:
        return node, None
    lop, prim_path = _lop_camera(camera)
    if not lop.stage().GetPrimAtPath(prim_path):
        raise ValueError(f"{lop.path()} has no prim {prim_path}.")
    imported = hou.node("/obj").createNode("lopimportcam", "mcp_lop_camera")
    imported.parm("loppath").set(lop.path())
    imported.parm("primpath").set(prim_path)
    return imported, imported
