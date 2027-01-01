"""The source ranges of a volume shader, against the field that each one reads.

A volume shader maps a field through a ramp. The ramp sees only the values from
the start to the end of its source range: every value past the end gets the
last colour, and nothing reports it.
"""
import hou
import numpy

from . import parameters

VOLUME_NAME = "_volumename"
# A smaller share of the voxels is noise that a picture does not show.
SHARE = 0.001


def of(path):
    """Every source range that the shader at `path`, or a shader inside it,
    reads now: [{"parm", "field", "start", "end"}]."""
    node = hou.node(path)
    if node is None:
        raise ValueError(f"Node not found: {path}")
    found = _within(node)
    if not found:
        raise ValueError(f"{path} has no source range in use that names its volume. Give a "
                         f"volume shader, such as a Karma Pyro Shader, or the material "
                         f"builder that holds it.")
    return found


def _within(node):
    """The ranges of the outermost shaders. The shaders inside one get their
    ranges from it, so their own values do not count."""
    if any(parm.name().endswith(VOLUME_NAME) for parm in node.parms()):
        return _ranges(node)
    return [one for child in node.children() for one in _within(child)]


def _ranges(shader):
    names = {_stem(parm.name()[:-len(VOLUME_NAME)]): parm for parm in shader.parms()
             if parm.name().endswith(VOLUME_NAME)}
    found = []
    for pair in shader.parmTuples() if names else ():
        name = pair.name()
        volume = names.get(_stem(name[:-len("range")])) if name.endswith("range") else None
        if volume is None or len(pair) != 2 or parameters.inert(pair[0]):
            continue
        # A "... Source Volume" menu at its first item reads the density.
        menu = shader.parm(volume.name()[:-len("name")])
        if menu is not None and menu.eval() == 0:
            volume = names.get("density", volume)
        found.append({"parm": pair[0].node().path() + "/" + name, "field": volume.eval(),
                      "start": pair[0].eval(), "end": pair[1].eval()})
    return found


def _stem(name):
    return name.replace("_", "").removesuffix("source")


def cover(one, numbers, highest):
    """What the range leaves out of the field. `numbers` are its values that
    are not 0."""
    above = float((numbers > one["end"]).mean()) if numbers.size else 0.0
    below = float((numbers < one["start"]).mean()) if numbers.size else 0.0
    report = {**one, "share_above_end": round(above, 4), "share_below_start": round(below, 4)}
    if above >= SHARE:
        report["warning"] = (f"{above:.1%} of the voxels of {one['field']} that are not 0 are "
                             f"above the end of this range, {one['end']:g}, and the maximum is "
                             f"{highest:g}. The ramp gives all of them one value, so the "
                             f"detail there is flat.")
    return report


def not_zero(values):
    numbers = numpy.asarray(values, dtype=numpy.float64).ravel()
    return numbers[numbers != 0]
