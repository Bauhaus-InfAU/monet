"""Reference pictures in _shared/references/. Nothing in there is sent unless a run names it and its purpose."""
from datetime import date
from pathlib import Path

from .api import Input
from .errors import MonetError
from .images import Box, crop, load, pixel_box, png_bytes, save_png, shrink
from .settings import MAX_VIEW_SIDE
from .store import lock, read_json, slug, write_json

PURPOSES = ("mood", "style", "material", "object")
MIN_SIDE = 300          # smaller crops are enlarged for sending


def _folder(monet: Path) -> Path:
    return Path(monet) / "_shared" / "references"


def index(monet: Path) -> dict:
    """All references by name."""
    file = _folder(monet) / "index.json"
    return read_json(file) if file.is_file() else {}


def add(monet: Path, file: Path, name: str, purpose: str, box: Box | None, closeups: list[tuple[str, Box]], note: str,
        painted: bool = False) -> str:
    """Save a picture for one purpose. All areas are fractions of the picture as it was given."""
    clean = slug(name)
    if not clean or clean.startswith("_") or clean == "index":
        raise MonetError(f'"{name}" cannot be used as a name for a reference. Please choose another one.')
    if purpose in ("material", "object") and not box:
        raise MonetError(f"Reference for {purpose}: the crop is missing. Give the area that shows only the {purpose}.")
    files = {slug(label): label for label, _ in closeups}
    if purpose == "style" and (not 3 <= len(closeups) <= 5 or len(files) != len(closeups) or "" in files or "whole" in files):
        raise MonetError("A style needs 3 to 5 close-ups with different names, each of an area with different marks.")
    picture = load(file)
    for area in [box, *(b for _, b in closeups)]:
        if area:
            pixel_box(picture.size, area)           # complain before anything is written

    root = _folder(monet)
    root.mkdir(parents=True, exist_ok=True)
    with lock(root / ".lock"):
        known = index(monet)
        if clean in known:
            raise MonetError(f'There is already a reference called "{clean}".')
        if box:
            (root / "_full").mkdir(exist_ok=True)
            save_png(picture, root / "_full" / f"{clean}.png")
        main = crop(picture, box) if box else picture
        entry = {"purpose": purpose, "note": note, "source": Path(file).name, "added": date.today().isoformat()}
        if purpose == "style":
            (root / clean).mkdir(exist_ok=True)
            save_png(main, root / clean / "whole.png")
            for label, area in closeups:
                save_png(crop(picture, area), root / clean / f"{slug(label)}.png")
            entry |= {"painted": painted, "closeups": [label for label, _ in closeups]}
        else:
            save_png(main, root / f"{clean}.png")
        write_json(root / "index.json", known | {clean: entry})
    return clean


def _parse(spec: str) -> tuple[str, str, str]:
    purpose, _, rest = spec.partition("=")
    name, _, label = rest.partition(":")
    if purpose not in PURPOSES or not name.strip():
        raise MonetError(f'"{spec}" is not clear. A reference is given as purpose=name, with one of: {", ".join(PURPOSES)}.')
    return purpose, slug(name), label.strip()


def _entry(monet: Path, purpose: str, name: str) -> dict:
    known = index(monet)
    if name not in known:
        raise MonetError(f'There is no reference called "{name}". References here: {", ".join(known) or "none yet"}.')
    if known[name]["purpose"] != purpose:
        raise MonetError(f'"{name}" was saved as {known[name]["purpose"]}. To use the picture as {purpose}, add it for that too.')
    return known[name]


def is_painted(monet: Path, spec: str) -> bool:
    purpose, name, _ = _parse(spec)
    return purpose == "style" and _entry(monet, purpose, name)["painted"]


def resolve(monet: Path, spec: str) -> list[Input]:
    """The pictures for one reference, such as "mood=blue-hour" or "material=timber:all parapets"."""
    purpose, name, label = _parse(spec)
    entry = _entry(monet, purpose, name)
    root = _folder(monet)
    if purpose == "style":
        whole = png_bytes(shrink(load(root / name / "whole.png"), MAX_VIEW_SIDE))
        return [Input("style", whole)] + [Input("closeup", png_bytes(shrink(load(root / name / f"{slug(c)}.png"), MAX_VIEW_SIDE)), c)
                                          for c in entry["closeups"]]
    if purpose in ("material", "object") and not label:
        raise MonetError(f"What is this {purpose} for? Write it like {purpose}={name}:the facade of the left building")
    picture = shrink(load(root / f"{name}.png"), MAX_VIEW_SIDE)
    if max(picture.size) < MIN_SIDE:
        print(f'The reference "{name}" is small ({picture.width} x {picture.height} pixels). A larger picture would work better.')
        factor = MIN_SIDE / max(picture.size)
        picture = picture.resize((max(1, round(picture.width * factor)), max(1, round(picture.height * factor))))
    return [Input(purpose, png_bytes(picture), label)]
