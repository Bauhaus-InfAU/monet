"""Changing one area. Outside the mask every pixel stays as it was."""
import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .errors import MonetError
from .images import Fit, fit, load, pad, shrink, unpad
from .settings import MAX_2K_PIXELS

MIN_CUT = 512
MARGIN = 256


def mask(size: tuple[int, int], shapes: list[list[tuple[float, float]]]) -> Image.Image:
    """White where something changes. The corners are fractions of the picture."""
    m = Image.new("L", size, 0)
    draw = ImageDraw.Draw(m)
    for shape in shapes:
        if len(shape) < 3 or any(not 0 <= n <= 1 for corner in shape for n in corner):
            raise MonetError("A shape needs at least 3 corners, each given as x,y between 0 and 1.")
        draw.polygon([(x * size[0], y * size[1]) for x, y in shape], fill=255)
    return m


def load_mask(path: Path, size: tuple[int, int]) -> Image.Image:
    m = load(path).convert("L")
    if m.size != size:
        raise MonetError(f"The mask has another size ({m.width} x {m.height}) than the image ({size[0]} x {size[1]}).")
    return m.point(lambda v: 255 if v >= 128 else 0)


def check(m: Image.Image) -> None:
    if not m.getbbox():
        raise MonetError("The mask is empty. Mark the area that changes in white.")
    if m.histogram()[255] > 0.95 * m.width * m.height:
        raise MonetError("That is the whole picture. Adjust the image instead of editing one area.")


def preview(img: Image.Image, m: Image.Image) -> Image.Image:
    """The picture with the area in red, to look at before paying."""
    tinted = Image.composite(Image.blend(img, Image.new("RGB", img.size, (255, 0, 60)), 0.45), img, m)
    return shrink(tinted, 1600)


def _span(low: int, high: int, size: int, least: int) -> tuple[int, int]:
    """Widen low to high by the margin, at least to `least`, and push it inside the picture."""
    length = min(size, max(least, high - low + 2 * max(MARGIN, round((high - low) * 0.25))))
    start = min(max(0, (low + high - length) // 2), size - length)
    return start, start + length


def crop_box(m: Image.Image) -> tuple[int, int, int, int]:
    """The part that is sent: everything at 2K, a cut around the mask for larger pictures."""
    if m.width * m.height <= MAX_2K_PIXELS:
        return 0, 0, m.width, m.height
    l, t, r, b = m.getbbox()
    wide, high = _span(l, r, m.width, MIN_CUT), _span(t, b, m.height, MIN_CUT)
    flattest = math.ceil(max(wide[1] - wide[0], high[1] - high[0]) / 8)         # the model knows nothing flatter than 8:1
    wide, high = _span(l, r, m.width, max(MIN_CUT, flattest)), _span(t, b, m.height, max(MIN_CUT, flattest))
    return wide[0], high[0], wide[1], high[1]


def prepare(img: Image.Image, m: Image.Image, box: tuple[int, int, int, int]) -> tuple[Image.Image, Image.Image, Fit]:
    """Picture and mask as they are sent, both in the same size."""
    cut, cut_mask = img.crop(box), m.crop(box)
    f = fit(cut.size)
    cut = pad(cut, f)
    wider = Image.new("L", f.size, 0)
    wider.paste(cut_mask, f.offset)
    factor = math.sqrt(MAX_2K_PIXELS / (cut.width * cut.height))
    if factor < 1:
        print("The area is larger than the model can draw at full size, so it becomes a little softer than the rest.")
        size = int(cut.width * factor), int(cut.height * factor)
        cut, wider = cut.resize(size, Image.LANCZOS), wider.resize(size, Image.NEAREST)
    return cut, wider, f


def put_back(original: Image.Image, changed: Image.Image, m: Image.Image) -> Image.Image:
    """The change inside the mask, with a narrow soft edge that lies completely inside it."""
    radius = max(2, 0.001 * max(m.size))
    area = m.histogram()[255]
    while True:
        blurred = m.filter(ImageFilter.GaussianBlur(radius)) if radius >= 0.5 else m
        share = ImageChops.darker(blurred.point(lambda v: max(0, 2 * v - 255)), m)
        kept = sum(v * n for v, n in enumerate(share.histogram())) / 255
        if blurred is m or (kept >= 0.5 * area and share.getextrema()[1] == 255):
            break
        radius /= 2                 # the soft edge would swallow a thin area
    return Image.composite(changed, original, share)


def place(original: Image.Image, reply: Image.Image, m: Image.Image, box: tuple[int, int, int, int], f: Fit) -> Image.Image:
    """Google's answer, cut back and put into the original picture."""
    part = unpad(reply, f).resize((box[2] - box[0], box[3] - box[1]), Image.LANCZOS)
    whole = original.copy()
    whole.paste(part, box[:2])
    return put_back(original, whole, m)
