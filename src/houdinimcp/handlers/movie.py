"""A movie from rendered frames, with their straight alpha put over a backdrop
first. An encoder that drops the alpha turns a thin volume into a solid shape."""
import os
import subprocess

import hou

from . import viewport
from .sheets import _encoder

# Without a backdrop, the Dark Grey colour scheme of the viewport.
DEFAULT_SCHEME = "dg"


def scheme_colours(scheme):
    """(top, bottom) RGB of the viewport background in a colour scheme: the
    suffix of a 3DSceneColors file of this Houdini, for example "dg" or "light"."""
    folder = os.path.join(hou.text.expandString("$HFS"), "houdini", "config")
    path = os.path.join(folder, "3DSceneColors" + (f".{scheme}" if scheme else ""))
    if not os.path.isfile(path):
        known = sorted(name.split(".", 1)[1] for name in os.listdir(folder)
                       if name.startswith("3DSceneColors."))
        raise ValueError(f"There is no colour scheme '{scheme}'. Use one of {known}, an RGB "
                         f"colour, or [top RGB, bottom RGB].")
    values = {}
    with open(path) as handle:
        for line in handle:
            parts = line.split("#", 1)[0].split()
            if len(parts) >= 2:
                values[parts[0].rstrip(":")] = parts[1:]

    def colour(key):
        found = values[key]
        if found[0].startswith("@"):
            return colour(found[0][1:])
        return [float(one) for one in found[:3]]

    return colour("BackgroundColor"), colour("BackgroundBottomColor")


def backdrop_colours(backdrop):
    """(top, bottom) RGB from 0 to 1: a scheme name, one RGB, or two RGBs."""
    if backdrop is None or isinstance(backdrop, str):
        return scheme_colours(backdrop or DEFAULT_SCHEME)
    if len(backdrop) == 2 and all(isinstance(one, (list, tuple)) for one in backdrop):
        return list(backdrop[0]), list(backdrop[1])
    return list(backdrop), list(backdrop)


def encode(files, output, fps, backdrop=None):
    """Put each frame over the backdrop and write an H.264 movie at `output`."""
    import OpenImageIO
    folder = viewport.new_file("mcp_movie", "")
    os.makedirs(folder)
    first = OpenImageIO.ImageInput.open(files[0])
    if not first:
        raise ValueError(f"Cannot read {files[0]}: {OpenImageIO.geterror()}")
    width, height = first.spec().width, first.spec().height
    first.close()
    top, bottom = backdrop_colours(backdrop)
    ground = OpenImageIO.ImageBuf(OpenImageIO.ImageSpec(width, height, 3, "uint8"))
    OpenImageIO.ImageBufAlgo.fill(ground, top, bottom)
    ground_path = os.path.join(folder, "backdrop.png")
    ground.write(ground_path)
    listing = os.path.join(folder, "frames.txt")
    with open(listing, "w") as handle:
        handle.write("ffconcat version 1.0\n")
        for path in files:
            handle.write(f"file '{os.path.abspath(path).replace(os.sep, '/')}'\n"
                         f"duration {1.0 / fps}\n")
    output = os.path.abspath(output)
    os.makedirs(os.path.dirname(output), exist_ok=True)
    # overlay reads the alpha of the frames as straight alpha. The encoder
    # refuses an odd width or height.
    result = subprocess.run(
        [_encoder(), "-y", "-loglevel", "error", "-loop", "1", "-i", ground_path,
         "-safe", "0", "-f", "concat", "-i", listing, "-filter_complex",
         "[0:v][1:v]overlay=shortest=1:format=rgb,scale=trunc(iw/2)*2:trunc(ih/2)*2,"
         "format=yuv420p", "-r", str(fps), "-frames:v", str(len(files)), "-c:v", "libopenh264",
         output], capture_output=True, text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode != 0 or not os.path.isfile(output):
        raise RuntimeError(f"The encoder failed: {result.stderr.strip()[-600:]}")
    return output
