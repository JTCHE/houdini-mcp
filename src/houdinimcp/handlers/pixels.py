"""What the pixels of an image file hold: the facts that tell an empty or a
clamped picture from a good one. A renderer can write such a picture and
report no error."""
import numpy

# A drawn picture with more of its drawn pixels at full white than this share
# has lost its detail to the clamp.
CLAMPED_LIMIT = 0.1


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


def statistics(path):
    """The share of pixels with alpha 0, the share of drawn pixels at full
    white, and whether every pixel has one value."""
    pixels = read(path)
    colour = pixels[..., :3] if pixels.shape[-1] >= 3 else pixels[..., :1]
    alpha = pixels[..., 3] if pixels.shape[-1] == 4 else numpy.ones(pixels.shape[:2])
    drawn = alpha > 0
    clamped = (colour.max(axis=-1) >= 1.0) & drawn
    return {"alpha_zero_share": round(float(1.0 - drawn.mean()), 4),
            "clamped_share": round(float(clamped.sum() / max(int(drawn.sum()), 1)), 4),
            "uniform": bool((pixels == pixels[0, 0]).all())}


def warnings(path):
    """The warnings that the pixels of one picture give, as text."""
    found = statistics(path)
    if found["alpha_zero_share"] == 1.0:
        return found, [f"{path} is empty: alpha is 0 in every pixel."]
    if found["uniform"]:
        return found, [f"{path} holds one colour in every pixel: nothing was drawn."]
    if found["clamped_share"] > CLAMPED_LIMIT:
        return found, [f"{path}: {found['clamped_share']:.0%} of the drawn pixels are at full "
                       f"white. The picture is clamped and its detail is lost."]
    return found, []


def spread(path):
    """The standard deviation of the brightness of a picture, from 0 to 255.
    Near 0 the picture is one colour, also when noise or a soft gradient makes
    its pixels differ a little."""
    pixels = read(path)
    colour = pixels[..., :3] if pixels.shape[-1] >= 3 else pixels[..., :1]
    return round(float(colour.mean(axis=-1).std() * 255.0), 2)
