"""Opening, saving and fitting pictures."""
import io
import math
import os
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from .errors import MonetError
from .settings import RATIOS

PAUSE = 0.05        # seconds between two tries to replace a file
Box = tuple[float, float, float, float]     # x, y, width, height as fractions of the picture


def load(path: Path) -> Image.Image:
    """Open any picture upright, in RGB, with transparent parts on white."""
    try:
        with Image.open(path) as f:
            img = ImageOps.exif_transpose(f)
            if img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info:
                img = img.convert("RGBA")
                return Image.alpha_composite(Image.new("RGBA", img.size, "white"), img).convert("RGB")
            return img.convert("RGB")
    except FileNotFoundError:
        raise MonetError(f"This picture does not exist: {path}") from None
    except OSError:
        raise MonetError(f"This file cannot be opened as a picture: {path}") from None


def png_bytes(img: Image.Image) -> bytes:
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def swap(tmp: str, path: Path) -> None:
    """Put a finished file in its place. Windows refuses while another program has the old one open, so try for a second."""
    for attempt in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 19:
                raise MonetError(f"This file is open in another program, please close it: {path}") from None
            time.sleep(PAUSE)


def save_png(img: Image.Image, path: Path) -> None:
    """Write a complete file or none."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            img.save(f, "PNG")
        swap(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _scale(img: Image.Image, factor: float) -> Image.Image:
    if factor >= 1:
        return img
    return img.resize((max(1, int(img.width * factor)), max(1, int(img.height * factor))), Image.LANCZOS)


def shrink(img: Image.Image, side: int) -> Image.Image:
    return _scale(img, side / max(img.size))


def shrink_pixels(img: Image.Image, pixels: int) -> Image.Image:
    return _scale(img, math.sqrt(pixels / (img.width * img.height)))


def pixel_box(size: tuple[int, int], box: Box) -> tuple[int, int, int, int]:
    """Fractions to left, top, right, bottom in pixels."""
    x, y, w, h = box
    if min(x, y) < 0 or min(w, h) <= 0 or x + w > 1.0001 or y + h > 1.0001:
        raise MonetError("An area is given as x,y,width,height, each between 0 and 1 and inside the picture.")
    return round(x * size[0]), round(y * size[1]), round((x + w) * size[0]), round((y + h) * size[1])


def crop(img: Image.Image, box: Box) -> Image.Image:
    return img.crop(pixel_box(img.size, box))


@dataclass
class Fit:
    """How a picture was widened to a proportion that the model knows."""
    ratio: str
    size: tuple[int, int]
    offset: tuple[int, int]
    original: tuple[int, int]


def fit(size: tuple[int, int]) -> Fit:
    w, h = size
    ratio = min(RATIOS, key=lambda r: abs(math.log(RATIOS[r] / (w / h))))
    target = RATIOS[ratio]
    if abs(w / h / target - 1) <= 0.01:
        return Fit(ratio, (w, h), (0, 0), (w, h))
    new = (round(h * target), h) if w / h < target else (w, round(w / target))
    return Fit(ratio, new, ((new[0] - w) // 2, (new[1] - h) // 2), (w, h))


def pad(img: Image.Image, f: Fit) -> Image.Image:
    if f.size == img.size:
        return img
    (left, top), (w, h) = f.offset, img.size
    a = np.pad(np.asarray(img), ((top, f.size[1] - h - top), (left, f.size[0] - w - left), (0, 0)), mode="edge")
    return Image.fromarray(a)


def unpad(img: Image.Image, f: Fit) -> Image.Image:
    """Cut a result back to the original picture. The result may have another size than the one that was sent."""
    if f.size == f.original:
        return img
    sx, sy = img.width / f.size[0], img.height / f.size[1]
    left, top = round(f.offset[0] * sx), round(f.offset[1] * sy)
    return img.crop((left, top, left + round(f.original[0] * sx), top + round(f.original[1] * sy)))


def from_bytes(data: bytes, mode: str = "RGB") -> Image.Image:
    return Image.open(io.BytesIO(data)).convert(mode)
