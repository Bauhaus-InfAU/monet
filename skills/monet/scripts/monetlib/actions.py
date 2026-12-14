"""What the commands do. Each one gets the parsed options and returns the answer for Claude."""
import platform
import time
from dataclasses import asdict
from collections.abc import Callable
from pathlib import Path

from . import api, edit as editing, refs, roles
from .errors import ApiFailed, MonetError
from .images import Fit, fit, from_bytes, load, pad, png_bytes, save_png, shrink, unpad
from .key import find_key
from .money import estimate, guard, in_words
from .settings import MAX_VIEW_SIDE, MODEL
from .store import ImageFolder

PICTURES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}


def connect(monet: Path):
    found = find_key(monet)
    if not found:
        raise MonetError("There is no Google API key yet. Get one at https://aistudio.google.com/apikey and write it as "
                         f"GEMINI_API_KEY=... into a file called .env in the project folder, or for all projects into "
                         f"{Path.home() / '.monet' / '.env'}.")
    return api.client(found[0])


# free commands

def check(a) -> dict:
    found = find_key(a.monet)
    return {"python": platform.python_version(), "key": f"found in {found[1]}" if found else "missing",
            "project": (a.monet / "_shared" / "project.md").is_file()}


def latest(a) -> dict:
    """The newest picture, and how many of the folders could have been meant."""
    newest = []
    for folder in a.folder:
        files = [p for p in folder.glob("*") if p.suffix.lower() in PICTURES] if folder.is_dir() else []
        if files:
            newest.append(max(files, key=lambda p: p.stat().st_mtime))
    if not newest:
        raise MonetError("There are no pictures in " + ", ".join(map(str, a.folder)))
    file = max(newest, key=lambda p: p.stat().st_mtime)
    return {"file": str(file), "hours": int((time.time() - file.stat().st_mtime) / 3600), "folders_with_pictures": len(newest)}


def new(a) -> dict:
    old = load(a.import_file) if a.import_file else None
    folder = ImageFolder.create(a.monet, a.image, view=a.view, start_after=a.start_after)
    if a.ratio:
        folder.set_info(ratio=a.ratio)
    answer = {"image": folder.name, "folder": str(folder.path), "brief": str(folder.brief_file)}
    if old:
        id = folder.reserve("import", number=int(a.as_version.lstrip("v")))
        save_png(old, folder.file(id))
        folder.save_recipe(id, {"state": "done", "view": folder.current_view(), "note": "imported"})
        folder.write_history()
        answer["version"] = id
    return answer


def set_view(a) -> dict:
    return {"view": ImageFolder.open(a.monet, a.image).add_view(a.view)}


def add_ref(a) -> dict:
    return {"reference": refs.add(a.monet, a.file, a.name, a.purpose, a.crop, a.closeup, a.note, a.painted)}


def list_refs(a) -> dict:
    return {"references": refs.index(a.monet)}


# paid commands

def ask_price(a, req: api.Request, outputs: int, calls: int = 1) -> dict | None:
    """Checks the price. Returns the answer if only an estimate was wanted."""
    cost = estimate(req.operation, req.size, outputs, calls)
    if a.estimate:
        return {"estimate": round(cost, 2), "text": req.text, "inputs": [i.role for i in req.inputs]}
    guard(req.size, outputs, cost, a.approved)
    print(f"Estimated cost: {in_words(cost)}.", flush=True)
    return None


def run(folder: ImageFolder, client, id: str, req: api.Request, recipe: dict) -> api.Reply:
    """One paid call. The recipe is written before and after, so a failed call is on record too."""
    folder.save_recipe(id, {
        "view": folder.current_view(), "note": "", "status": "", "reason": "", **recipe,
        "model": MODEL, "size": req.size, "ratio": req.ratio, "thinking": req.thinking, "transparent": req.transparent,
        "text": req.text,
        "inputs": [{"role": i.role, "label": i.label, "annotation": i.annotation, "file": folder.keep_sent(i.data)}
                   for i in req.inputs]})
    try:
        reply = api.send(client, req)
    except ApiFailed as e:
        folder.save_recipe(id, {"state": "failed", "error": str(e)})
        raise
    folder.save_recipe(id, {"cost": reply.cost, "tokens": reply.usage, "seconds": reply.seconds})
    return reply


def finish(folder: ImageFolder, id: str, img, reply: api.Reply) -> dict:
    save_png(img, folder.file(id))
    folder.save_recipe(id, {"state": "done"})
    folder.write_history()
    print(f"{id} is ready after {reply.seconds:.0f} seconds, {in_words(reply.cost)}: {folder.file(id)}", flush=True)
    return {"id": id, "file": str(folder.file(id)), "cost": reply.cost}


def several(folder: ImageFolder, client, req: api.Request, recipe: dict, count: int, place: Callable, parent: str | None = None) -> dict:
    """Same request several times. `place` turns Google's picture into the result. Stops at the first error, keeps what is there."""
    made = []
    for _ in range(count):
        id = folder.reserve(req.operation, parent=parent)
        try:
            reply = run(folder, client, id, req, recipe)
        except ApiFailed as e:
            e.details = {"images": made, "cost": round(sum(i["cost"] for i in made), 4)}
            raise
        made.append(finish(folder, id, place(from_bytes(reply.images[-1])), reply))
    return {"images": made, "cost": round(sum(i["cost"] for i in made), 4)}


def fitted(f: Fit | None) -> dict | None:
    return asdict(f) if f else None


def fit_from(saved: dict | None) -> Fit | None:
    return Fit(**{k: tuple(v) if isinstance(v, list) else v for k, v in saved.items()}) if saved else None


def cut_back(f: Fit | None) -> Callable:
    return lambda img: unpad(img, f) if f else img


def prepare(path: Path) -> tuple[bytes, Fit]:
    """A view or a sketch as it is sent: not too large, in a proportion that the model knows."""
    img = shrink(load(path), MAX_VIEW_SIDE)
    f = fit(img.size)
    return png_bytes(pad(img, f)), f


def make(a) -> dict:
    folder = ImageFolder.open(a.monet, a.image)
    brief = folder.brief()
    if not brief:
        raise MonetError(f"The brief is still empty. It belongs into {folder.brief_file}")
    if a.count < 1:
        raise MonetError("At least one image has to be made.")
    inputs, f = [], None
    if view := folder.current_view():
        data, f = prepare(folder.path / view)
        inputs.append(api.Input("view", data))
    if a.sketch:
        inputs.append(api.Input("sketch", prepare(a.sketch)[0]))
    for spec in a.ref:
        inputs += refs.resolve(a.monet, spec)
    painted = a.painted or any(refs.is_painted(a.monet, spec) for spec in a.ref)
    inputs, text = roles.build(inputs, brief, painted, finished=False)
    req = api.Request("make", inputs, text, "2K", ratio=f.ratio if f else folder.info()["ratio"] or "4:3")
    if answer := ask_price(a, req, a.count, a.count):
        return answer
    return several(folder, connect(a.monet), req, {"view": view, "note": a.note, "refs": a.ref, "fit": fitted(f)}, a.count,
                   cut_back(f))


def again(a) -> dict:
    """The same request once more, from the recipe alone."""
    folder = ImageFolder.open(a.monet, a.image)
    old = folder.recipe(a.version)
    if old["operation"] not in ("make", "edit"):
        raise MonetError(f"{a.version} was not made from a brief, so it cannot be made again this way.")
    req = api.Request(old["operation"], [api.Input(i["role"], folder.sent(i["file"]), i["label"], i["annotation"]) for i in old["inputs"]],
                      old["text"], old["size"], old["ratio"], old["thinking"], old["transparent"])
    if answer := ask_price(a, req, 1):
        return answer
    place = placing(folder, old) if old["operation"] == "edit" else cut_back(fit_from(old["fit"]))
    kept = {k: old[k] for k in ("view", "refs", "fit", "mask", "box", "adjusted") if k in old}
    return several(folder, connect(a.monet), req, kept | {"note": f"same recipe as {a.version}"}, 1, place, old["parent"])


def mask(a) -> dict:
    folder = ImageFolder.open(a.monet, a.image)
    folder.finished(a.version)
    img = load(folder.file(a.version))
    m = editing.mask(img.size, a.shape)
    editing.check(m)
    file, look = folder.work / f"mask_{a.version}.png", folder.work / f"mask_{a.version}.jpg"
    save_png(m, file)
    editing.preview(img, m).save(look, quality=88)
    return {"mask": str(file), "preview": str(look)}


def placing(folder: ImageFolder, recipe: dict) -> Callable:
    """Puts an edited area back into the picture it came from."""
    original = load(folder.file(recipe["parent"]))
    m = from_bytes(folder.sent(recipe["mask"]), "L")
    return lambda img: editing.place(original, img, m, tuple(recipe["box"]), fit_from(recipe["fit"]))


def edit(a) -> dict:
    folder = ImageFolder.open(a.monet, a.image)
    old = folder.finished(a.version)
    if not a.text.strip():
        raise MonetError("Describe what the area looks like afterwards.")
    img = load(folder.file(a.version))
    m = editing.load_mask(a.mask, img.size)
    editing.check(m)
    box = editing.crop_box(m)
    part, part_mask, f = editing.prepare(img, m, box)
    more = [i for spec in a.ref for i in refs.resolve(a.monet, spec)]
    inputs = [api.Input("picture", png_bytes(part), annotation="base_image"), api.Input("mask", png_bytes(part_mask), annotation="mask")]
    req = api.Request("edit", inputs + more, roles.build_edit(more, a.text.strip()), "2K", thinking="medium")
    if answer := ask_price(a, req, 1):
        return answer
    client = connect(a.monet)
    recipe = {"view": old.get("view"), "note": a.note or a.text.strip(), "refs": a.ref, "fit": fitted(f), "box": box,
              "mask": folder.keep_sent(png_bytes(m)), "parent": a.version}
    return several(folder, client, req, recipe, 1, placing(folder, recipe), a.version)
