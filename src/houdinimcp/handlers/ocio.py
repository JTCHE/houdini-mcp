"""The colour management of the session, and a picture for the eye: a scene
linear render through the default view transform. Karma writes scene linear
values into a PNG with no view transform, so such a picture looks flat."""
import os

import hou

# Formats that hold display values: a scene linear render in one looks wrong.
DISPLAY_FORMATS = (".png", ".jpg", ".jpeg", ".bmp", ".gif")


def colour_management():
    """$OCIO, the rendering colour space, and the default display and view."""
    import PyOpenColorIO
    config = PyOpenColorIO.GetCurrentConfig()
    display = config.getDefaultDisplay()
    rendering = config.getColorSpace("scene_linear")
    return {"config": hou.Color.ocio_configPath(), "OCIO": hou.getenv("OCIO"),
            "rendering_space": rendering.getName() if rendering else None,
            "display": display, "view": config.getDefaultView(display)}


def display_format_warning(files):
    """A warning when a render writes scene linear values into a display format."""
    flat = [path for path in files if os.path.splitext(path)[1].lower() in DISPLAY_FORMATS]
    if not flat:
        return None
    return (f"{os.path.basename(flat[0])} is a display format, and the renderer writes the "
            f"scene linear values into it with no view transform: it looks flat. Render to "
            f"EXR and give review_png=true for a picture through the view transform.")


def review_png(path):
    """Write `path` through the default display and view as a PNG beside it."""
    import OpenImageIO
    managed = colour_management()
    source = OpenImageIO.ImageBuf(path)
    shown = OpenImageIO.ImageBufAlgo.ociodisplay(
        source, managed["display"], managed["view"], fromspace=managed["rendering_space"],
        unpremult=True, colorconfig=managed["config"])
    if shown.has_error:
        raise RuntimeError(f"The view transform of {path} failed: {shown.geterror()}")
    output = os.path.splitext(path)[0] + "_review.png"
    shown.write(output, "uint8")
    return output
