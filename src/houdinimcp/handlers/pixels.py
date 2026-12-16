"""What the pixels of an image file hold: the facts that tell an empty picture
from a good one. A viewer or a renderer can write such a picture and report no
error."""


def read(path):
    """The pixels of an image file as floats from 0 to 1, [row, column, channel]."""
    import OpenImageIO
    image = OpenImageIO.ImageInput.open(path)
    if not image:
        raise ValueError(f"Cannot read {path}: {OpenImageIO.geterror()}")
    try:
        return image.read_image("float")
    finally:
        image.close()


def spread(path):
    """The standard deviation of the brightness of a picture, from 0 to 255.
    Near 0 the picture is one colour, also when noise or a soft gradient makes
    its pixels differ a little."""
    pixels = read(path)
    colour = pixels[..., :3] if pixels.shape[-1] >= 3 else pixels[..., :1]
    return round(float(colour.mean(axis=-1).std() * 255.0), 2)
