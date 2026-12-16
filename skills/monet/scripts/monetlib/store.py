"""One folder per image: brief, view, versions and, in _work/, a recipe for every version."""
import hashlib
import json
import os
import re
import tempfile
import time
import unicodedata
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

from .errors import MonetError
from .images import load, save_png, swap

RESERVED = {"_shared", "_old", "prompts", "results", "starters", "references", "context", "images"}
MARKER = "<!-- history, written by monet -->"
HEADING = "## History"
ID = re.compile(r"(layers_)?v(\d+)(_\d+k)?(_\d+)?")
OWN_LINE = re.compile(r"- \*\*(layers_)?v\d+(_\d+k)?(_\d+)?:\*\* ")
OWN_HEADING = re.compile(rf"^{re.escape(HEADING)}[ \t]*\n*(?={OWN_LINE.pattern}|\Z)", re.M)


def slug(name: str) -> str:
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        name = unicodedata.normalize("NFC", name).lower().replace(a, b)
    name = unicodedata.normalize("NFD", name)
    name = "".join(c for c in name if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9_]+", "-", name).strip("-")


def replace_file(path: Path, data: bytes) -> None:
    """Write a complete file or none."""
    fd, tmp = tempfile.mkstemp(suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        swap(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def read_text(path: Path) -> str:
    """Text as Windows editors save it: UTF-8, UTF-16 or the old Western encoding."""
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16", errors="replace")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", errors="replace")
    return text.replace("\r\n", "\n")


def write_json(path: Path, data: dict) -> None:
    replace_file(path, json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8"))


def read_json(path: Path) -> dict:
    """Windows refuses to open a file while another run replaces it, so try a few times."""
    for attempt in range(20):
        try:
            return json.loads(path.read_text("utf-8"))
        except PermissionError:
            if attempt == 19:
                raise MonetError(f"This file is open in another program, please close it: {path}") from None
            time.sleep(0.05)


def read_recipe(path: Path) -> dict:
    r = read_json(path)
    if r["operation"] == "enlarge":     # its name in version 2.0.0
        r["operation"] = "upscale"
    return r


@contextmanager
def lock(path: Path, wait: float = 10, stale: float = 120):
    end = time.monotonic() + wait
    while True:
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except (FileExistsError, PermissionError):
            try:
                if time.time() - path.stat().st_mtime > stale:
                    path.unlink(missing_ok=True)
                    continue
            except OSError:
                pass
            if time.monotonic() > end:
                raise MonetError(f"Another monet run is still busy here. If none is running, delete {path}") from None
            time.sleep(0.05)
    try:
        yield
    finally:
        path.unlink(missing_ok=True)


def usable_name(name: str) -> str:
    clean = slug(name)
    if not clean or clean in RESERVED or clean.startswith("_"):
        raise MonetError(f'"{name}" cannot be used as a name for an image. Please choose another one.')
    return clean


class ImageFolder:
    def __init__(self, monet: Path, name: str):
        self.name = name
        self.path = Path(monet) / name
        self.work = self.path / "_work"
        self.brief_file = self.path / "brief.md"

    @classmethod
    def create(cls, monet: Path, name: str, view: Path | None = None, branched_from: dict | None = None,
               start_after: int = 0) -> "ImageFolder":
        clean = usable_name(name)
        folder = cls(monet, clean)
        if folder.path.exists():
            raise MonetError(f'There is already an image called "{clean}".')
        picture = load(view) if view else None          # a broken picture leaves no folder behind
        (folder.work / "sent").mkdir(parents=True)
        write_json(folder.work / "image.json", {"name": clean, "created": datetime.now().isoformat(timespec="seconds"),
                                                "branched_from": branched_from, "start_after": start_after, "ratio": None})
        if picture:
            save_png(picture, folder.path / "view.png")
        folder.set_brief("")
        return folder

    @classmethod
    def open(cls, monet: Path, name: str) -> "ImageFolder":
        folder = cls(monet, slug(name))
        if not (folder.work / "image.json").is_file():
            known = ", ".join(f.name for f in list_images(monet)) or "none yet"
            raise MonetError(f'There is no image called "{name}". Images here: {known}.')
        return folder

    # image.json

    def info(self) -> dict:
        return read_json(self.work / "image.json")

    def set_info(self, **values) -> None:
        with lock(self.work / ".lock"):
            write_json(self.work / "image.json", self.info() | values)

    # views

    def _views(self) -> list[str]:
        found = [(int(m[1] or 1), p.name) for p in self.path.glob("view*.png")
                 if (m := re.fullmatch(r"view(?:_(\d+))?\.png", p.name))]
        return [name for _, name in sorted(found)]

    def current_view(self) -> str | None:
        return (self._views() or [None])[-1]

    def add_view(self, path: Path) -> str:
        last = self.current_view()
        number = int(re.search(r"\d+", last)[0]) if last and last != "view.png" else 1
        name = f"view_{number + 1}.png" if last else "view.png"
        save_png(load(path), self.path / name)
        return name

    # brief and history

    def _split(self) -> tuple[str, list[str]]:
        """The brief and the lines of the history.

        People edit this file by hand. Everything that monet did not write itself belongs to the brief, wherever it stands,
        and nothing that monet wrote does, even if the marker or the heading is gone.
        """
        if not self.brief_file.exists():
            return "", []
        text = read_text(self.brief_file)
        start = re.search(rf"^{re.escape(MARKER)}", text, re.M) or OWN_HEADING.search(text)
        before, after = (text[:start.start()], text[start.start():]) if start else (text, "")
        mine = [line for line in after.splitlines() if not OWN_LINE.match(line) and line.strip() not in (MARKER, HEADING)]
        brief = [line for line in before.splitlines() if not OWN_LINE.match(line)]
        history = [line for line in text.splitlines() if OWN_LINE.match(line)]
        return "\n\n".join(p for p in ("\n".join(brief).strip(), "\n".join(mine).strip()) if p), history

    def brief(self) -> str:
        return self._split()[0]

    def _write_brief(self, brief: str, history: list[str]) -> None:
        text = "\n".join([brief.strip(), "", MARKER, HEADING, *([""] if history else []), *history])
        replace_file(self.brief_file, (text + "\n").encode("utf-8"))

    def set_brief(self, text: str) -> None:
        with lock(self.work / ".lock"):
            self._write_brief(text, self._split()[1])

    def write_history(self) -> None:
        with lock(self.work / ".lock"):
            lines = []
            for r in reversed(self.recipes()):
                if r["state"] != "done":
                    continue
                source = r.get("parent") or ("from the view" if r.get("view", self.current_view()) else "from the brief")
                line = f"- **{r['id']}:** " + ", ".join(x for x in (source, " ".join((r.get("note") or "").split())) if x)
                if r.get("status") == "favourite":
                    line += ". Favourite"
                elif r.get("status") == "rejected":
                    line += ". Rejected" + (f": {' '.join(r['reason'].split())}" if r.get("reason") else "")
                lines.append(line)
            self._write_brief(self._split()[0], lines)

    # versions

    def file(self, id: str) -> Path:
        return self.path / id if id.startswith("layers_") else self.path / f"{self.name}_{id}.png"

    def _highest(self) -> int:
        names = [p.stem for p in self.work.glob("*.json")]
        names += [p.stem[len(self.name) + 1:] for p in self.path.glob(f"{self.name}_v*.png")]
        return max([int(m[2]) for n in names if (m := ID.fullmatch(n))] + [self.info()["start_after"]])

    def reserve(self, operation: str, parent: str | None = None, size: str | None = None, number: int | None = None) -> str:
        """Take a free id. The recipe file is the claim, so parallel runs never get the same one."""
        if operation in ("upscale", "layers"):
            base = f"layers_{parent}" if operation == "layers" else f"{parent}_{size.lower()}"
            candidates = (base if n == 1 else f"{base}_{n}" for n in range(1, 1000))
        elif number:
            candidates = iter([f"v{number}"])
        else:
            start = self._highest() + 1
            candidates = (f"v{n}" for n in range(start, start + 1000))
        for id in candidates:
            if self.file(id).exists():          # a file that someone put there by hand
                continue
            try:
                with open(self.work / f"{id}.json", "x", encoding="utf-8") as f:
                    json.dump({"id": id, "image": self.name, "time": datetime.now().isoformat(), "operation": operation,
                               "parent": parent, "state": "running"}, f)
                return id
            except FileExistsError:
                continue
        raise MonetError(f"There is already a version {id}.")

    def save_recipe(self, id: str, recipe: dict) -> None:
        path = self.work / f"{id}.json"
        write_json(path, read_json(path) | recipe)

    def recipe(self, id: str) -> dict:
        path = self.work / f"{id}.json"
        if not ID.fullmatch(id) or not path.is_file():
            known = ", ".join(r["id"] for r in self.recipes() if r["state"] == "done") or "none yet"
            raise MonetError(f'"{self.name}" has no version {id}. Versions: {known}.')
        return read_recipe(path)

    def finished(self, id: str) -> dict:
        """The recipe of a version that can be used further."""
        r = self.recipe(id)
        if r["state"] != "done" or not self.file(id).exists():
            raise MonetError(f"There is no picture for {id}, so it cannot be used.")
        return r

    def ancestors(self, id: str) -> list[dict]:
        """The recipe of a version and of everything it was made from, newest first."""
        found = [self.recipe(id)]
        while found[-1]["parent"]:
            found.append(self.recipe(found[-1]["parent"]))
        return found

    def recipes(self) -> list[dict]:
        """All recipes, oldest first."""
        found = []
        for p in self.work.glob("*.json"):
            if m := ID.fullmatch(p.stem):
                try:
                    found.append((read_recipe(p), int(m[2])))
                except json.JSONDecodeError:        # another run is just claiming this number
                    continue
        return [r for r, n in sorted(found, key=lambda x: (x[0]["time"], x[1]))]

    def set_status(self, id: str, status: str, reason: str = "") -> None:
        self.recipe(id)
        self.save_recipe(id, {"status": status, "reason": reason})
        self.write_history()

    # sent pictures

    def keep_sent(self, data: bytes) -> str:
        name = hashlib.sha256(data).hexdigest()[:12] + ".png"
        path = self.work / "sent" / name
        if not path.exists():
            replace_file(path, data)
        return name

    def sent(self, name: str) -> bytes:
        return (self.work / "sent" / name).read_bytes()


def list_images(monet: Path) -> list[ImageFolder]:
    return [ImageFolder(monet, p.parent.parent.name) for p in sorted(Path(monet).glob("*/_work/image.json"))]


def default_version(folder: ImageFolder) -> str:
    """The newest favourite, otherwise the newest version that was not rejected. Upscaled pictures and layers do not count."""
    done = [r for r in folder.recipes() if r["state"] == "done" and re.fullmatch(r"v\d+", r["id"])]
    if not done:
        raise MonetError(f'"{folder.name}" has no finished version yet.')
    favourites = [r for r in done if r.get("status") == "favourite"]
    return (favourites or [r for r in done if r.get("status") != "rejected"] or done)[-1]["id"]


def rename(monet: Path, old: str, new: str) -> ImageFolder:
    """Rename folder, pictures and all links to them. If a file is open elsewhere, nothing changes."""
    folder, clean = ImageFolder.open(monet, old), usable_name(new)
    target = ImageFolder(monet, clean)
    if target.path.exists():
        raise MonetError(f'There is already an image called "{clean}".')
    for r in folder.recipes():
        if r["state"] == "running" and datetime.now() - datetime.fromisoformat(r["time"]) < timedelta(minutes=15):
            raise MonetError(f"{r['id']} is still being made. Please rename afterwards.")
    moves = [(p, p.with_name(clean + p.name[len(folder.name):])) for p in folder.path.glob(f"{folder.name}_v*.png")]
    moves.append((folder.path, target.path))
    done = []
    try:
        for a, b in moves:
            os.rename(a, b)
            done.append((a, b))
    except OSError:
        for a, b in reversed(done):
            os.rename(b, a)
        raise MonetError("A picture or the folder is open in another program. Nothing was renamed. "
                         "Please close it and try again.") from None
    target.set_info(name=clean)
    for r in target.recipes():
        target.save_recipe(r["id"], {"image": clean})
    for other in list_images(monet):
        source = other.info()["branched_from"]
        if source and source["image"] == folder.name:
            other.set_info(branched_from=source | {"image": clean})
    return target
