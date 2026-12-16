"""Material handlers: list, read, make and assign materials, and material builders."""
import hou


def list_materials(mat_path="/mat"):
    """List all materials in a material network."""
    mat_node = hou.node(mat_path)
    if not mat_node:
        raise ValueError(f"Material network not found: {mat_path}")
    materials = []
    for child in mat_node.children():
        materials.append({
            "name": child.name(),
            "path": child.path(),
            "type": child.type().name(),
        })
    return {"path": mat_path, "count": len(materials), "materials": materials}


def get_material_info(path):
    """Get detailed info about a material node."""
    node = hou.node(path)
    if not node:
        raise ValueError(f"Material not found: {path}")
    parms = {}
    for parm in node.parms():
        if not parm.isAtDefault():
            parms[parm.name()] = str(parm.eval())
    return {
        "path": node.path(),
        "type": node.type().name(),
        "label": node.type().description(),
        "non_default_parms": parms,
    }


def create_material_network(parent_path="/obj", name="matnet"):
    """Create a material network (matnet) node."""
    parent = hou.node(parent_path)
    if not parent:
        raise ValueError(f"Parent not found: {parent_path}")
    node = parent.createNode("matnet", node_name=name)
    return {"path": node.path(), "name": node.name()}


def assign_material(node_path, material_path):
    """Assign a material to a node by setting shop_materialpath."""
    node = hou.node(node_path)
    if not node:
        raise ValueError(f"Node not found: {node_path}")
    mat = hou.node(material_path)
    if not mat:
        raise ValueError(f"Material not found: {material_path}")
    parm = node.parm("shop_materialpath")
    if parm:
        parm.set(material_path)
        return {"path": node_path, "material": material_path, "assigned": True}
    # Try to find material parm in SOP context
    geo_node = node.node("material1")
    if geo_node:
        mp = geo_node.parm("shop_materialpath1")
        if mp:
            mp.set(material_path)
            return {"path": node_path, "material": material_path, "assigned": True}
    raise ValueError(f"No material parameter found on {node_path}")


def list_material_types():
    """List available material/shader node types."""
    result = []
    for cat_name, cat in hou.nodeTypeCategories().items():
        if cat_name not in ("Shop", "Vop"):
            continue
        for name, nt in cat.nodeTypes().items():
            if "shader" in name.lower() or "material" in name.lower():
                result.append({
                    "name": name,
                    "category": cat_name,
                    "label": nt.description(),
                })
    return {"count": len(result), "types": result}


# The kinds of material builder: the tab menu mask, the render context, the
# folder label and the node name that the SideFX shelf tools give each one.
_BUILDERS = {"karma": ("KARMAMTLX_TAB_MASK", "kma", "Karma Material Builder", "karmamaterial"),
             "materialx": ("MTLX_TAB_MASK", "mtlx", "MaterialX Builder", "mtlxmaterial")}
# The output of the builder that a shader feeds, by the data type of its first output.
_OUTPUT_BY_TYPE = {"atmosphere": "volume", "displacement": "displacement"}


def material_builder(parent_path=None, kind="karma", name=None, shader_path=None):
    """Make a Karma or MaterialX material builder in `parent_path`.

    Without `shader_path` the builder holds the default shaders of the shelf
    tool. With it, the shader and the nodes upstream of it move into the
    builder, the shader feeds the output for its type (surface, volume or
    displacement), and the builder takes the name of the shader, so the
    Material Library entries that named the shader name the builder.
    """
    import voptoolutils

    if kind not in _BUILDERS:
        raise ValueError(f"material_type must be one of {', '.join(_BUILDERS)}, not '{kind}'.")
    mask_name, render_context, label, default_name = _BUILDERS[kind]
    mask = getattr(voptoolutils, mask_name)
    shader = hou.node(shader_path) if shader_path else None
    if shader_path and shader is None:
        raise ValueError(f"Node not found: {shader_path}")
    parent = shader.parent() if shader else hou.node(parent_path or "")
    if parent is None:
        raise ValueError("material_builder needs parent_path (a Material Library LOP or a "
                         "material network), or path (a shader to move into a builder).")
    if shader is None:
        # The setup of the shelf tool, with its default shaders.
        builder = voptoolutils._setupMtlXBuilderSubnet(
            destination_node=parent, name=name or default_name, mask=mask,
            folder_label=label, render_context=render_context)
        return {"path": builder.path(), "kind": kind,
                "children": [child.name() for child in builder.children()]}
    return _move_shader(parent, shader, kind, name, mask, render_context, label)


def _move_shader(parent, shader, kind, name, mask, render_context, label):
    import voptoolutils

    old_name = shader.name()
    upstream = [node for node in shader.inputAncestors() if node.parent() == parent]
    moving = upstream + [shader]
    builder = parent.createNode("subnet")
    builder.setShaderLanguageName("MaterialX")
    voptoolutils._addMtlSubnetParms(builder, mask, render_context, label)
    builder.node("suboutput1").destroy()
    builder.node("subinput1").setName("inputs")
    copies = dict(zip(moving, builder.copyItems(moving)))
    inner = copies[shader]
    kind_of_output = _OUTPUT_BY_TYPE.get(shader.outputDataTypes()[0], "surface")
    output = builder.createNode("suboutput", "Material_Outputs_and_AOVs")
    output.setInput(0, inner)
    output.parm("name1").set(kind_of_output)
    output.setPosition(inner.position() + hou.Vector2(3, 0))
    if kind == "karma":
        properties = builder.createNode("kma_material_properties", "material_properties")
        output.setInput(1, properties)
        properties.setPosition(inner.position() + hou.Vector2(0, -2))
    builder.node("inputs").setPosition(
        hou.Vector2(min(node.position()[0] for node in copies.values()) - 3,
                    inner.position()[1]))
    builder.setMaterialFlag(True)
    builder.setPosition(shader.position())
    # A node that still feeds a node outside the builder stays where it is.
    kept = [node.path() for node in moving
            if any(reader not in moving for reader in node.outputs())]
    for node in moving:
        if node.path() not in kept:
            node.destroy()
    builder.setName(name or old_name, unique_name=True)
    renamed = _rename_library_entries(parent, old_name, builder.name())
    report = {"path": builder.path(), "kind": kind, "shader": inner.path(),
              "output": kind_of_output, "moved": [copies[node].path() for node in moving]}
    if kept:
        report["kept"] = kept
        report["note"] = ("These nodes still feed nodes outside the builder, so a copy went "
                          "in and the original stays.")
    if renamed:
        report["library_entries"] = renamed
    return report


def _rename_library_entries(parent, old_name, new_name):
    """Point the matnodeN entries of a Material Library at the builder."""
    changed = []
    if old_name == new_name:
        return changed
    for parm in parent.parms():
        if parm.name().startswith("matnode") and parm.evalAsString() == old_name:
            parm.set(new_name)
            changed.append(parm.name())
    return changed
