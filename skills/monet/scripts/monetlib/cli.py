"""The commands that Claude calls. The last line of every answer is one JSON object."""
import argparse
import json
import platform
import sys
from pathlib import Path

from .errors import MonetError
from .key import find_key


def check(a) -> dict:
    found = find_key(a.monet)
    return {"python": platform.python_version(), "key": f"found in {found[1]}" if found else "missing",
            "project": (a.monet / "_shared" / "project.md").is_file()}


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="monet")
    commands = p.add_subparsers(dest="command", required=True)

    def command(name, run, help):
        c = commands.add_parser(name, help=help)
        c.add_argument("--monet", type=Path, required=True, help="the monet folder of the project")
        c.set_defaults(run=run)
        return c

    command("check", check, "is everything set up?")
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
