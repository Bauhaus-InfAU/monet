"""The commands that Claude calls. The last line of every answer is one JSON object."""
import argparse
import json
import re
import sys
import traceback
from pathlib import Path

from . import actions
from .errors import MonetError
from .key import hide
from .refs import PURPOSES
from .settings import RATIOS


def version(text: str) -> str:
    if not re.fullmatch(r"v\d+(_\d+k)?(_\d+)?", text):
        raise argparse.ArgumentTypeError(f'"{text}" is not a version. Versions look like v7 or v7_4k.')
    return text


def plain_version(text: str) -> str:
    if not re.fullmatch(r"v\d+", text):
        raise argparse.ArgumentTypeError(f'"{text}" is not a version number. It looks like v7.')
    return text


def box(text: str) -> tuple[float, ...]:
    try:
        x, y, w, h = (float(n) for n in text.split(","))
        return x, y, w, h
    except ValueError:
        raise argparse.ArgumentTypeError(f'"{text}" is not an area. It looks like 0.1,0.5,0.4,0.2 (x,y,width,height).') from None


def named_box(text: str) -> tuple[str, tuple[float, ...]]:
    name, _, area = text.partition("=")
    return name.strip(), box(area)


def shape(text: str) -> list[tuple[float, float]]:
    try:
        return [(float(x), float(y)) for x, y in (corner.split(",") for corner in text.split())]
    except ValueError:
        raise argparse.ArgumentTypeError(f'"{text}" is not a shape. It looks like "0.1,0.2 0.4,0.2 0.4,0.6".') from None


def named_text(text: str) -> tuple[str, str]:
    name, _, description = text.partition("=")
    return name.strip(), description.strip()


def canvas(text: str) -> tuple[int, int]:
    try:
        w, h = (int(n) for n in text.split(","))
        assert w > 0 and h > 0
        return w, h
    except (ValueError, AssertionError):
        raise argparse.ArgumentTypeError(f'"{text}" is not a size. It looks like 6000,8000.') from None


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="monet")
    commands = p.add_subparsers(dest="command", required=True)

    def command(name, help, image=True, paid=False, run=None):
        c = commands.add_parser(name, help=help)
        c.add_argument("--monet", type=Path, required=True, help="the monet folder of the project")
        if image:
            c.add_argument("--image", required=True, help="name of the image")
        if paid:
            c.add_argument("--approved", type=float, metavar="DOLLARS", help="the amount the user said yes to")
            c.add_argument("--estimate", action="store_true", help="show text and cost, send nothing")
        c.set_defaults(run=run or getattr(actions, name.replace("-", "_")))
        return c

    command("check", "is everything set up?", image=False)

    c = command("latest", "the newest picture in one or more folders", image=False)
    c.add_argument("--folder", type=Path, action="append", required=True)

    c = command("new", "start an image")
    c.add_argument("--view", type=Path)
    c.add_argument("--ratio", choices=RATIOS, help="only without a view")
    c.add_argument("--import", dest="import_file", type=Path, help="a picture that becomes the first version")
    c.add_argument("--as", dest="as_version", type=plain_version, default="v1")
    c.add_argument("--start-after", type=int, default=0, help="highest number of an old project")

    c = command("set-view", "use a new capture of the same view")
    c.add_argument("--view", type=Path, required=True)

    c = command("branch", "a new image that starts with the same brief and view")
    c.add_argument("--to", required=True, help="what is different, for the name")
    c.add_argument("--version", type=version, help="the version the idea came from")

    c = command("mark", "note what the user thinks of a version")
    c.add_argument("--version", type=version, required=True)
    g = c.add_mutually_exclusive_group(required=True)
    g.add_argument("--favourite", action="store_true")
    g.add_argument("--rejected", metavar="REASON")
    g.add_argument("--clear", action="store_true")

    c = command("rename", "give an image another name")
    c.add_argument("--to", required=True)

    command("list", "all images with their versions", image=False, run=actions.list_all)

    c = command("add-ref", "save a reference picture for one purpose", image=False)
    c.add_argument("--file", type=Path, required=True)
    c.add_argument("--name", required=True)
    c.add_argument("--purpose", choices=PURPOSES, required=True)
    c.add_argument("--crop", type=box, metavar="X,Y,W,H", help="the part that matters, as fractions of the picture")
    c.add_argument("--closeup", type=named_box, action="append", default=[], metavar="NAME=X,Y,W,H", help="3 to 5 for a style")
    c.add_argument("--painted", action="store_true", help="this style is painted or drawn")
    c.add_argument("--note", default="", help="what to take from it")

    command("refs", "list the reference pictures", image=False, run=actions.list_refs)

    c = command("make", "make images from the brief", paid=True)
    c.add_argument("--count", type=int, default=2)
    c.add_argument("--version", type=version, help="adjust this finished version as a whole instead of starting from the view")
    c.add_argument("--text", default="", help="what changes, only with --version")
    c.add_argument("--allow-second-adjustment", action="store_true")
    c.add_argument("--note", default="", help="what is different this time, for the history")
    c.add_argument("--sketch", type=Path, help="a copy of the view with marks")
    c.add_argument("--painted", action="store_true", help="a painted or drawn look")
    c.add_argument("--ref", action="append", default=[], metavar="PURPOSE=NAME[:FOR WHAT]",
                   help="mood=dusk, style=dry-brush, material=timber:the facade, object=trolley:the trolley by the door")

    c = command("mask", "mark an area of a version, free")
    c.add_argument("--version", type=version, required=True)
    c.add_argument("--shape", type=shape, action="append", required=True, metavar="'X,Y X,Y X,Y'", help="corners as fractions")

    c = command("edit", "change one area of a version", paid=True)
    c.add_argument("--version", type=version, required=True)
    c.add_argument("--mask", type=Path, required=True, help="white where something changes, same size as the image")
    c.add_argument("--text", required=True, help="what the area looks like afterwards")
    c.add_argument("--note", default="")
    c.add_argument("--ref", action="append", default=[], metavar="PURPOSE=NAME:FOR WHAT", help="material or object")

    c = command("enlarge", "enlarge a version, or any picture, for print", paid=True)
    c.add_argument("--version", type=version, help="default: newest favourite, otherwise newest version")
    c.add_argument("--file", type=Path, help="a picture from elsewhere, --image then names its new folder")
    c.add_argument("--size", choices=("2K", "4K", "8K"), default="4K")

    c = command("layers", "take a version apart for Photoshop", paid=True)
    c.add_argument("--version", type=version, help="default: newest favourite, otherwise newest version")
    c.add_argument("--mode", choices=("split", "extract"), required=True,
                   help="split: background and 2 to 5 objects; extract: objects only")
    c.add_argument("--layer", type=named_text, action="append", required=True, metavar="NAME=DESCRIPTION",
                   help="from back to front, the shadow named with its object")
    c.add_argument("--marked", type=Path, help="extract: a copy with a mark on the object that is meant")
    c.add_argument("--area", type=box, metavar="X,Y,W,H", help="extract: send only this part, for more detail")
    c.add_argument("--canvas", type=canvas, metavar="W,H", help="size of the files, if not the size of the picture")

    c = command("again", "make a version again from its recipe", paid=True)
    c.add_argument("--version", type=version, required=True)
    return p


def main(argv: list[str] | None = None) -> int:
    a = parser().parse_args(argv)
    try:
        answer = a.run(a)
    except MonetError as e:
        print(e)
        print(json.dumps({"error": str(e), **getattr(e, "details", {})}, ensure_ascii=False))
        return e.exit_code
    except Exception as e:
        print(hide(traceback.format_exc()), file=sys.stderr)
        print(json.dumps({"error": f"A fault in monet itself: {type(e).__name__}: {hide(str(e))}"}, ensure_ascii=False))
        return 1
    print(json.dumps(answer, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
