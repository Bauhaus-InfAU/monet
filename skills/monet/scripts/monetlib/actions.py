"""What the commands do. Each one gets the parsed options and returns the answer for Claude."""
import platform
import time
from dataclasses import asdict
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path

from PIL import Image

from . import api, edit as editing, layers as taking_apart, refs, roles
from .errors import AfterPayment, ApiFailed, MonetError
from .images import Fit, fit, from_bytes, load, pad, pixel_box, png_bytes, save_png, shrink, shrink_pixels, unpad
from .key import find_key, hint
from .money import estimate, guard, in_words
from .settings import MAX_2K_PIXELS, MAX_LAYERS, MAX_VIEW_SIDE, MIN_PIXELS_FOR_8K, MODEL, PIXELS
from .store import ImageFolder, default_version, list_images, rename as rename_folder, slug

PICTURES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}


def connect(monet: Path):
    found = find_key(monet)
    if not found:
        raise MonetError("There is no Google API key yet. Get one at https://aistudio.google.com/apikey and write it as "
                         f"GEMINI_API_KEY=... into a file called .env in the project folder, or for all projects into "
                         f"{Path.home() / '.monet' / '.env'}. {hint(monet)}".strip())
    return api.client(found[0])


# free commands

def check(a) -> dict:
    found = find_key(a.monet)
    return {"python": platform.python_version(), "key": f"found in {found[1]}" if found else "missing",
            **({} if found else {"hint": hint(a.monet)}),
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
        answer["version"] = take_in(folder, old, int(a.as_version.lstrip("v")))
    return answer


def take_in(folder: ImageFolder, img, number: int) -> str:
    """Save a picture that was not made here as a version."""
    id = folder.reserve("import", number=number)
    save_png(img, folder.file(id))
    folder.save_recipe(id, {"state": "done", "view": folder.current_view(), "note": "imported"})
    folder.write_history()
    return id


def set_view(a) -> dict:
    return {"view": ImageFolder.open(a.monet, a.image).add_view(a.view)}


def branch(a) -> dict:
    """A new image that starts with a copy of brief and view."""
    old = ImageFolder.open(a.monet, a.image)
    recipe = old.finished(a.version) if a.version else None
    end = slug(a.to).removeprefix(f"{old.name}_")
    if not end:
        raise MonetError(f'"{a.to}" cannot be used as a name for an image. Please choose another one.')
    view = recipe.get("view") if recipe else old.current_view()
    folder = ImageFolder.create(a.monet, f"{old.name}_{end}", view=old.path / view if view else None,
                                branched_from={"image": old.name, "version": a.version})
    folder.set_info(ratio=old.info()["ratio"])
    folder.set_brief(old.brief())
    return {"image": folder.name, "folder": str(folder.path), "brief": str(folder.brief_file)}


def mark(a) -> dict:
    status = "favourite" if a.favourite else "" if a.clear else "rejected"
    ImageFolder.open(a.monet, a.image).set_status(a.version, status, a.rejected or "")
    return {"version": a.version, "status": status}


def rename(a) -> dict:
    folder = rename_folder(a.monet, a.image, a.to)
    return {"image": folder.name, "folder": str(folder.path)}


def list_all(a) -> dict:
    images = []
    for folder in list_images(a.monet):
        recipes = folder.recipes()
        done = [r for r in recipes if r["state"] == "done"]
        images.append({
            "name": folder.name, "view": folder.current_view(), "branched_from": folder.info()["branched_from"],
            "default": default_version(folder) if done else None,
            "versions": [{k: r.get(k) or ("" if k in ("note", "status") else None) for k in ("id", "operation", "parent", "note", "status")}
                         for r in done],
            "unfinished": [{k: r.get(k) for k in ("id", "state", "error")} for r in recipes if r["state"] != "done"]})
    return {"images": images}


def add_ref(a) -> dict:
    return {"reference": refs.add(a.monet, a.file, a.name, a.purpose, a.crop, a.closeup, a.note, a.painted)}


def list_refs(a) -> dict:
    return {"references": refs.index(a.monet)}


# paid commands

def ask_price(a, req: api.Request, outputs: int, calls: int = 1) -> dict | None:
    """Checks the price. Returns the answer if only an estimate was wanted."""
    cost = estimate(req.operation, req.size, outputs, calls)
    if a.estimate:
        what = f"{outputs} image{'s' if outputs > 1 else ''} at {req.size}, about {in_words(cost)}"
        return {"estimate": round(cost, 2), "text": req.text, "inputs": [i.role for i in req.inputs],
                "next": f'Description for the paid call, which the user sees: "{a.command.capitalize()}: {what}"'}
    guard(req.size, outputs, cost, a.approved)
    print(f"Estimated cost: {in_words(cost)}.", flush=True)
    return None


@contextmanager
def paid_call(folder: ImageFolder, client, id: str, req: api.Request, recipe: dict):
    """One paid call. Inside the `with` the result is worked on and saved.

    The recipe is written before and after, so a failed call is on record too. Google's pictures stay in _work/ until
    everything is saved. If something goes wrong in between, the picture is not lost and nobody has to pay again.
    """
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
    kept = []
    try:
        for n, data in enumerate(reply.images):
            path = folder.work / f"{id}_raw_{n}.png"
            path.write_bytes(data)
            kept.append(path)
        folder.save_recipe(id, {"cost": reply.cost, "tokens": reply.usage, "seconds": reply.seconds})
        yield reply
    except Exception as e:
        try:
            folder.save_recipe(id, {"state": "unsaved", "error": str(e)})
        except Exception:
            pass
        error = AfterPayment(f"{id} was made and paid ({in_words(reply.cost)}), but could not be saved as usual. {e} "
                             + (f"Google's picture is kept: {', '.join(map(str, kept))}" if kept else "The picture could not be kept."))
        error.details = {"kept": [str(p) for p in kept], "cost": reply.cost}
        raise error from e
    for path in kept:
        try:
            path.unlink()
        except OSError:
            pass


def note_in_history(folder: ImageFolder) -> dict:
    """The picture is safe by now, so a history that cannot be written is only a warning."""
    try:
        folder.write_history()
        return {}
    except (MonetError, OSError) as e:
        return {"warning": f"The history in brief.md could not be updated. The next run does that. {e}"}


def finish(folder: ImageFolder, id: str, img, reply: api.Reply) -> dict:
    file = folder.file(id)
    if file.exists():
        raise MonetError(f"In the meantime someone put a file there: {file}")
    save_png(img, file)
    folder.save_recipe(id, {"state": "done"})
    print(f"{id} is ready after {reply.seconds:.0f} seconds, {in_words(reply.cost)}: {file}", flush=True)
    return {"id": id, "file": str(file), "cost": reply.cost, **note_in_history(folder)}


def several(folder: ImageFolder, client, req: api.Request, recipe: dict, count: int, place: Callable, parent: str | None = None) -> dict:
    """Same request several times. `place` turns Google's picture into the result. Stops at the first error, keeps what is there."""
    made = []
    for _ in range(count):
        try:
            id = folder.reserve(req.operation, parent=parent)
            with paid_call(folder, client, id, req, recipe) as reply:
                made.append(finish(folder, id, place(from_bytes(reply.images[-1])), reply))
        except Exception as e:
            if not made and not isinstance(e, MonetError):
                raise
            error = e if isinstance(e, (ApiFailed, AfterPayment)) or not made else AfterPayment(str(e))     # earlier images were paid
            details = getattr(e, "details", {})
            cost = sum(i["cost"] for i in made) + details.get("cost", 0)
            error.details = details | {"images": made, "cost": round(cost, 4)}
            raise error from e
    warning = next((i["warning"] for i in made if "warning" in i), None)
    return {"images": made, "cost": round(sum(i["cost"] for i in made), 4), **({"warning": warning} if warning else {})}


def fitted(f: Fit | None) -> dict | None:
    return asdict(f) if f else None


def fit_from(saved: dict | None) -> Fit | None:
    return Fit(**{k: tuple(v) if isinstance(v, list) else v for k, v in saved.items()}) if saved else None


def cut_back(f: Fit | None) -> Callable:
    return lambda img: unpad(img, f) if f else img


def prepare(path: Path, finished: bool = False) -> tuple[bytes, Fit]:
    """A picture as it is sent: not too large, in a proportion that the model knows. Finished ones are kept at 2K."""
    img = shrink_pixels(load(path), MAX_2K_PIXELS) if finished else shrink(load(path), MAX_VIEW_SIDE)
    f = fit(img.size)
    return png_bytes(pad(img, f)), f


def check_adjustment(folder: ImageFolder, id: str, second: bool) -> None:
    """Every pass over the whole picture drifts a little, so one is enough, and none after enlarging."""
    folder.finished(id)
    for r in folder.ancestors(id):
        if r["operation"] == "enlarge":
            raise MonetError(f"{id} comes from an enlarged picture, which is too large to be changed as a whole. "
                             f"Adjust {r['parent']} instead and enlarge it again.")
        if r.get("adjusted") and not second:
            raise MonetError(f"{id} was already adjusted once as a whole. A second time would let it drift. "
                             f"Start again from {r['parent']} and put both changes into one text.")


def make(a) -> dict:
    """New images from the brief, or with --version an adjustment of a finished one."""
    folder = ImageFolder.open(a.monet, a.image)
    brief = a.text.strip() if a.version else folder.brief()
    if a.version and not brief:
        raise MonetError("An adjustment needs --text with what changes.")
    if a.text and not a.version:
        raise MonetError("--text is only for adjusting a --version. For a new image the text belongs into the brief.")
    if not brief:
        raise MonetError(f"The brief is still empty. It belongs into {folder.brief_file}")
    if a.count < 1:
        raise MonetError("At least one image has to be made.")
    if a.version:
        check_adjustment(folder, a.version, a.allow_second_adjustment)
    inputs, f = [], None
    view = folder.recipe(a.version).get("view") if a.version else folder.current_view()
    first = folder.file(a.version) if a.version else folder.path / view if view else None
    if first:
        data, f = prepare(first, finished=bool(a.version))
        inputs.append(api.Input("view", data))
    if a.sketch:
        inputs.append(api.Input("sketch", prepare(a.sketch)[0]))
    for spec in a.ref:
        inputs += refs.resolve(a.monet, spec)
    painted = a.painted or any(refs.is_painted(a.monet, spec) for spec in a.ref)
    inputs, text = roles.build(inputs, brief, painted, finished=bool(a.version))
    req = api.Request("make", inputs, text, "2K", ratio=f.ratio if f else folder.info()["ratio"] or "4:3")
    if answer := ask_price(a, req, a.count, a.count):
        return answer
    recipe = {"view": view, "note": a.note or a.text.strip(), "refs": a.ref, "fit": fitted(f), "adjusted": bool(a.version)}
    return several(folder, connect(a.monet), req, recipe, a.count, cut_back(f), a.version)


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


def enlarge(a) -> dict:
    """Google's own upscaling. Takes the picture as it is and no text."""
    if a.file:
        folder, id, old, img = None, "v1", {}, load(a.file)
        if (a.monet / slug(a.image)).exists():
            raise MonetError(f'There is already an image called "{slug(a.image)}".')
    else:
        folder = ImageFolder.open(a.monet, a.image)
        id = a.version or default_version(folder)
        old = folder.finished(id)
        for r in folder.ancestors(id):
            if r["operation"] == "enlarge":
                raise MonetError(f"{id} comes from an enlarged picture. Enlarging twice lets it drift. "
                                 f"Enlarge {r['parent']} directly to {a.size} instead.")
        img = load(folder.file(id))
    pixels = img.width * img.height
    if pixels >= 0.9 * PIXELS[a.size]:
        raise MonetError(f"This picture already has {img.width} x {img.height} pixels, which is about {a.size} or more.")
    if a.size == "8K" and pixels < MIN_PIXELS_FOR_8K:
        raise MonetError(f"8K needs a 2K picture. This one has only {img.width} x {img.height} pixels.")
    req = api.Request("enlarge", [api.Input("picture", png_bytes(img))], None, a.size)
    if answer := ask_price(a, req, 1):
        return answer
    client = connect(a.monet)
    if folder is None:
        folder = ImageFolder.create(a.monet, a.image)
        take_in(folder, img, 1)
    new_id = folder.reserve("enlarge", parent=id, size=a.size)
    note = f"enlarged to {a.size}"
    warnings = []
    with paid_call(folder, client, new_id, req, {"view": old.get("view"), "note": note}) as reply:
        large = from_bytes(reply.images[-1])
        if abs(large.width / large.height / (img.width / img.height) - 1) > 0.01:
            warnings.append(f"The proportions differ from {id}. Please compare the two.")
            folder.save_recipe(new_id, {"note": f"{note}, the proportions differ from {id}"})
        image = finish(folder, new_id, large, reply)
    warnings += [image["warning"]] if "warning" in image else []
    return {"images": [image], "cost": reply.cost, **({"warning": " ".join(warnings)} if warnings else {})}


def layers(a) -> dict:
    """Split a picture into background and objects, or cut single objects out of it."""
    folder = ImageFolder.open(a.monet, a.image)
    id = a.version or default_version(folder)
    old = folder.finished(id)
    labels, texts = [n for n, _ in a.layer], [t for _, t in a.layer]
    splitting = a.mode == "split"
    if splitting and not 2 <= len(labels) < MAX_LAYERS:
        raise MonetError(f"Splitting needs 2 to {MAX_LAYERS - 1} named layers; the background comes by itself. "
                         "For one object, or for more, use extracting.")
    if not all(texts) or len({slug(n) for n in labels} - {""}) != len(labels):
        raise MonetError("Every layer needs its own name and a description, such as track=the track with its shadow on the path.")
    if splitting and (a.area or a.marked):
        raise MonetError("An area or a marked copy can only be used when extracting.")

    img = load(folder.file(id))
    if a.canvas and abs(a.canvas[0] / a.canvas[1] / (img.width / img.height) - 1) > 0.01:
        raise MonetError(f"The canvas has other proportions than {id} ({img.width} x {img.height}).")
    spot = pixel_box(img.size, a.area) if a.area else (0, 0, *img.size)
    part = shrink_pixels(img.crop(spot), MAX_2K_PIXELS)
    f = fit(part.size)
    inputs = [api.Input("picture", png_bytes(pad(part, f)))]
    text = taking_apart.split_text(texts) if splitting else taking_apart.extract_text(texts)
    if a.marked:
        inputs.append(api.Input("marked", png_bytes(shrink_pixels(load(a.marked), MAX_2K_PIXELS))))
        text += taking_apart.MARKED
    req = api.Request("layers", inputs, text, "2K", ratio=f.ratio if splitting else None, thinking="high", transparent=not splitting)
    wanted = len(labels) + splitting
    if answer := ask_price(a, req, wanted):
        return answer

    client = connect(a.monet)
    new_id = folder.reserve("layers", parent=id)
    note = f"{a.mode}: {', '.join(labels)}"
    recipe = {"view": old.get("view"), "note": note, "fit": fitted(f), "area": a.area}
    target = folder.file(new_id)

    def in_place(data: bytes):
        full = Image.new("RGBA", img.size, (0, 0, 0, 0))
        full.paste(unpad(from_bytes(data, "RGBA"), f).resize((spot[2] - spot[0], spot[3] - spot[1]), Image.LANCZOS), spot[:2])
        return full

    with paid_call(folder, client, new_id, req, recipe) as reply:
        pictures, warnings, answer = [in_place(data) for data in reply.images], [], {}
        if len(pictures) != wanted:
            warnings.append(f"Google returned {len(pictures)} instead of {wanted} layers, so they are only numbered.")
            names = [f"{n}_layer" for n in range(len(pictures))]
        else:
            names = [f"{n}_{slug(label)}" for n, label in enumerate((["background"] if splitting else []) + labels, 0 if splitting else 1)]
            for label, picture in zip(labels, pictures[splitting:]):
                lowest, highest = picture.getchannel("A").getextrema()
                if highest == 0:
                    warnings.append(f"{label} is empty.")
                elif lowest == 255 and not a.area:
                    warnings.append(f"{label} has no transparent background.")
            if splitting:
                save_png(pictures[0].convert("RGB"), folder.work / f"{new_id}_background.png")
                pictures[0] = taking_apart.clean_background(img, pictures[0], pictures[1:]).convert("RGBA")
                share = taking_apart.changed_share(img, taking_apart.stack(pictures))
                answer["changed_percent"] = round(100 * share, 1)
                print(f"{100 * share:.1f}% of the stacked picture differs visibly from {id}.")

        target.mkdir()
        for name, picture in zip(names, pictures):
            save_png(picture.resize(a.canvas, Image.LANCZOS) if a.canvas else picture, target / f"{name}.png")
        look = folder.work / f"{new_id}_sheet.jpg"
        taking_apart.sheet(dict(zip(names, pictures))).save(look, quality=88)
        folder.save_recipe(new_id, {"state": "done", "warnings": warnings, **answer})
    warnings += note_in_history(folder).values()
    if warnings:
        answer["warning"] = " ".join(warnings)
    return {"id": new_id, "folder": str(target), "files": [f"{n}.png" for n in names], "sheet": str(look), "cost": reply.cost, **answer}
