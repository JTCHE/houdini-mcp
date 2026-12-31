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
        [_encoder(), "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(fps),
         "-i", ground_path,
         "-safe", "0", "-f", "concat", "-i", listing, "-filter_complex",
         f"{NUMBERED.format(fps=fps)}[frames];"
         "[0:v][frames]overlay=shortest=1:format=rgb,"
         "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p", "-r", str(fps), "-frames:v", str(len(files)), "-c:v", "libopenh264",
         output], capture_output=True, text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode != 0 or not os.path.isfile(output):
        raise RuntimeError(f"The encoder failed: {result.stderr.strip()[-600:]}")
    _check(listing, len(files), output, ground_path)
    return output


# concat rounds each duration to 1/25 second, so the frames get their time from
# their number. Without it, or with another rate on the backdrop, overlay
# repeats frames, shows others late, and drops the last one.
NUMBERED = "[1:v]settb=1/{fps},setpts=N"


def _check(listing, count, output, ground_path):
    """Raise when a frame of the movie shows another file than its own."""
    import numpy
    ground = _small(["-i", ground_path])[..., :3]
    pictures = _small(["-safe", "0", "-f", "concat", "-i", listing])
    alpha = pictures[..., 3:] / 255
    wanted = pictures[..., :3] * alpha + ground * (1 - alpha)
    shown = _small(["-i", output])[..., :3]
    if len(shown) != count:
        raise RuntimeError(f"The movie {output} holds {len(shown)} frames, and {count} were "
                           f"given.")
    # The encoder shifts colours a little, the same in every frame.
    error = shown - wanted
    error -= error.mean(axis=0)
    axes = (1, 2, 3)
    for step in (-1, 1):
        change = numpy.roll(wanted, -step, axis=0) - wanted
        # How far the frame went to its neighbour: 0 is its own picture, 1 the other.
        gone = (error * change).sum(axis=axes) / numpy.maximum((change ** 2).sum(axis=axes), 1e-6)
        wrong = (numpy.abs(change).mean(axis=axes) > SEEN) & (gone > 0.5)
        # The first frame has no frame before it, and the last one none after it.
        wrong[0 if step == -1 else -1] = False
        if wrong.any():
            number = int(numpy.flatnonzero(wrong)[0]) + 1
            raise RuntimeError(f"Frame {number} of {count} in the movie {output} shows the "
                               f"picture of frame {number + step}. The frames on disk are "
                               f"right: {listing} lists them.")


# Two frames that differ less than this, of 255, look the same.
SEEN = 0.1


def _small(source):
    """Every frame of an ffmpeg input, as small RGBA pictures."""
    import numpy
    result = subprocess.run(
        [_encoder(), "-loglevel", "error", *source, "-vsync", "0",
         "-vf", f"scale={SMALL[0]}:{SMALL[1]}:flags=area", "-pix_fmt", "rgba",
         "-f", "rawvideo", "-"],
        capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode != 0:
        raise RuntimeError(f"The movie cannot be read back: "
                           f"{result.stderr.decode(errors='replace').strip()[-600:]}")
    return numpy.frombuffer(result.stdout, dtype=numpy.uint8).reshape(
        -1, SMALL[1], SMALL[0], 4).astype(numpy.float32)


SMALL = (96, 54)
