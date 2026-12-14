"""The commands that Claude calls. The last line of every answer is one JSON object."""
import argparse
import json
import re
import sys
from pathlib import Path

from . import actions
from .errors import MonetError
from .settings import RATIOS


def version(text: str) -> str:
    if not re.fullmatch(r"v\d+(_\d+k)?(_\d+)?", text):
        raise argparse.ArgumentTypeError(f'"{text}" is not a version. Versions look like v7 or v7_4k.')
    return text


def plain_version(text: str) -> str:
    if not re.fullmatch(r"v\d+", text):
        raise argparse.ArgumentTypeError(f'"{text}" is not a version number. It looks like v7.')
    return text


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="monet")
    commands = p.add_subparsers(dest="command", required=True)

    def command(name, help, image=True, paid=False):
        c = commands.add_parser(name, help=help)
        c.add_argument("--monet", type=Path, required=True, help="the monet folder of the project")
        if image:
            c.add_argument("--image", required=True, help="name of the image")
        if paid:
            c.add_argument("--approved", type=float, metavar="DOLLARS", help="the amount the user said yes to")
            c.add_argument("--estimate", action="store_true", help="show text and cost, send nothing")
        c.set_defaults(run=getattr(actions, name.replace("-", "_")))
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

    c = command("make", "make images from the brief", paid=True)
    c.add_argument("--count", type=int, default=2)
    c.add_argument("--note", default="", help="what is different this time, for the history")
    c.add_argument("--sketch", type=Path, help="a copy of the view with marks")
    c.add_argument("--painted", action="store_true", help="a painted or drawn look")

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
    print(json.dumps(answer, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
