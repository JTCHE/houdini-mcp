"""Parameters that name an attribute, a group or a field that is not there."""
import re

import hou

from . import find, parameter_state


def _known_names(node):
    """Every name that the geometry at a node's inputs really carries.

    A parameter that names an attribute, a group or a volume field turns its
    feature off in silence when the name matches nothing, so the list of names
    that do exist is what a caller needs to see.
    """
    names = {"attributes": set(), "groups": set(), "volumes": set()}
    # The node itself as well as its inputs: a solver SOP names the fields of
    # the simulation it makes, and those fields are not at its input.
    sources = [source for source in node.inputs() if source] + [node]
    for source in sources:
        try:
            geometry = source.geometry()
        except (hou.OperationFailed, AttributeError):
            continue
        if not geometry:
            continue
        for attribute in (list(geometry.pointAttribs()) + list(geometry.primAttribs())
                          + list(geometry.globalAttribs()) + list(geometry.vertexAttribs())):
            names["attributes"].add(attribute.name())
        for group in list(geometry.pointGroups()) + list(geometry.primGroups()):
            names["groups"].add(group.name())
        # A volume or a VDB carries its field name in the `name` primitive
        # attribute, which is also how a solver parameter names a field.
        if geometry.findPrimAttrib("name"):
            names["volumes"].update(geometry.primStringAttribValues("name"))
    return {kind: sorted(value) for kind, value in names.items()}


def _class_fixes(node):
    """Parameters that name an attribute without the class prefix it needs.

    Some nodes read "point.v", not "v". With the bare name they cook with no
    error, skip the attribute, and say so only in a warning.
    """
    fixes = []
    for warning in node.warnings():
        found = re.search(r"unrecognized class.*:\s*(\S+)\s*$", warning)
        if not found:
            continue
        name = found.group(1)
        classes = [kind for kind, find in (("point", "findPointAttrib"),
                                           ("vertex", "findVertexAttrib"),
                                           ("prim", "findPrimAttrib"))
                   if any(getattr(source.geometry(), find)(name)
                          for source in node.inputs() if source and source.geometry())]
        for parm in node.parms():
            if parm.parmTemplate().type() == hou.parmTemplateType.String                     and parm.evalAsString() == name:
                fixes.append({"parm": parm.name(), "value": name,
                              "write": f"{classes[0]}.{name}" if classes else None,
                              "why": f"the node needs the class before the name. It said: "
                                     f"{warning}" + ("" if classes else
                                                     f" No input carries {name}.")})
    return fixes


def validate_names(path):
    """Find parameters that name an attribute, group or field that does not exist.

    Houdini does not report this. The feature that reads the name simply does
    nothing, the node cooks with no error, and the result is wrong in a way
    that looks like a wrong choice of tool.
    """
    node = find.node(path)
    known = _known_names(node)
    every = set(known["attributes"]) | set(known["groups"]) | set(known["volumes"])
    unmatched = []
    for parm in node.parms():
        if parm.parmTemplate().type() != hou.parmTemplateType.String:
            continue
        if parm.isAtDefault() or parameter_state.inert(parm):
            continue
        try:
            value = parm.eval()
        except hou.OperationFailed:
            continue
        # Only a bare name can be an attribute, a group or a field. A path, a
        # pattern or an expression is something else.
        if not value or not value.replace("_", "").isalnum() or value == node.name():
            continue
        if value in every:
            continue
        unmatched.append({"parm": parm.name(), "label": parm.parmTemplate().label(),
                          "value": value})
    report = {"path": path}
    fixes = _class_fixes(node)
    if fixes:
        # First in the answer: a node warning inside a long report reads as a
        # broken node, when the fix is one value.
        report["fix_first"] = fixes
    return {
        **report,
        "reads_geometry_from": [one.path() for one in node.inputs() if one],
        "names_nothing": unmatched,
        "available": known,
        "note": ("Each parameter in names_nothing holds a bare name that no attribute, "
                 "group or volume of the input geometry carries. Houdini reports nothing "
                 "for this: the feature that reads the name does nothing. Confirm each "
                 "one against `available` before you change it; a name can also belong to "
                 "geometry that another input or a later frame makes."),
    }
