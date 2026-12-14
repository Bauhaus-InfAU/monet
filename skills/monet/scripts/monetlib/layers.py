"""Taking a picture apart for Photoshop. The texts follow Google's documentation and were tested, so change them with care."""
import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .images import shrink

VISIBLE = 5             # alpha above this belongs to the object, so shadows count
DIFFERENT = 25          # mean difference of a pixel that people notice
MARKED = (" Image 2 is a copy with a mark that shows which object is meant. Extract the marked object from image 1, without the mark.")


def _numbered(parts: list[str], last: str) -> str:
    items = [f"({n}) {p}" for n, p in enumerate(parts, 1)]
    return ", ".join(items[:-1]) + last + items[-1]


def split_text(names: list[str]) -> str:
    parts = ["the clean, fully inpainted background with all foreground subjects and their shadows removed"]
    parts += [f"{n}, isolated at the exact original position and size on a transparent background" for n in names]
    return (f"Decompose this image into {len(parts)} separate full-canvas registered layers, from back to front, keeping every element at "
            "its EXACT original pixel coordinates and scale (do not re-center, enlarge, or crop any layer): "
            + _numbered(parts, ", and ") + ".")


def extract_text(names: list[str]) -> str:
    start = (f"Extract 1 separate full-canvas transparent cutout from this image: {names[0]}" if len(names) == 1 else
             f"Extract {len(names)} separate full-canvas transparent cutouts from this image, returning one image per object in order: "
             + _numbered(names, " and " if len(names) == 2 else ", and "))
    return start + ". Keep each object at its original position, scale, lighting and edge detail on a transparent background."


def _widen(mask: np.ndarray, by: int) -> np.ndarray:
    """Everything within `by` pixels of the mask, along both axes."""
    for axis in (0, 1):
        n = mask.shape[axis]
        total = np.insert(np.cumsum(mask, axis=axis, dtype=np.int32), 0, 0, axis=axis)
        ends, starts = np.minimum(np.arange(n) + by + 1, n), np.maximum(np.arange(n) - by, 0)
        mask = np.take(total, ends, axis=axis) > np.take(total, starts, axis=axis)
    return mask


def clean_background(original: Image.Image, redrawn: Image.Image, others: list[Image.Image]) -> Image.Image:
    """The model redraws the whole background. Use that only where an object was, and the original everywhere else."""
    covered = np.zeros((original.height, original.width), bool)
    for layer in others:
        covered |= np.asarray(layer.getchannel("A")) > VISIBLE
    wide = Image.fromarray(_widen(covered, max(1, round(0.007 * original.width))).astype(np.uint8) * 255)
    soft = wide.filter(ImageFilter.GaussianBlur(0.003 * original.width))
    share = ImageChops.lighter(soft, Image.fromarray(covered.astype(np.uint8) * 255))
    return Image.composite(redrawn.convert("RGB"), original, share)


def stack(layers: list[Image.Image]) -> Image.Image:
    flat = layers[0].convert("RGBA")
    for layer in layers[1:]:
        flat = Image.alpha_composite(flat, layer)
    return flat.convert("RGB")


def changed_share(a: Image.Image, b: Image.Image) -> float:
    difference = np.abs(np.asarray(a, np.int16) - np.asarray(b, np.int16)).mean(axis=2)
    return float((difference > DIFFERENT).mean())


def sheet(layers: dict[str, Image.Image]) -> Image.Image:
    """All layers side by side on a chequered ground, to look at."""
    small = {name: shrink(img.convert("RGBA"), 700) for name, img in layers.items()}
    w, h = next(iter(small.values())).size
    columns = min(4, len(small))
    out = Image.new("RGB", (columns * (w + 10), math.ceil(len(small) / columns) * (h + 40)), "white")
    y, x = np.mgrid[:h, :w] // 20
    ground = Image.fromarray(np.where((x + y) % 2, 255, 215).astype(np.uint8)).convert("RGBA")
    for n, (name, img) in enumerate(small.items()):
        at = n % columns * (w + 10), n // columns * (h + 40)
        out.paste(Image.alpha_composite(ground, img).convert("RGB"), (at[0], at[1] + 30))
        ImageDraw.Draw(out).text((at[0] + 4, at[1] + 4), name, fill="black", font_size=20)
    return out
