"""Checks on the plugin as people install it."""
import json
import re
import shlex
import subprocess
from pathlib import Path

import pytest

from monetlib.cli import parser

ROOT = Path(__file__).parents[1]
SKILLS = ROOT / "skills"
TEXTS = [SKILLS / "monet" / "SKILL.md", *sorted((SKILLS / "monet" / "references").glob("*.md"))]


def files():
    """Everything that git has or would add."""
    out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [ROOT / line for line in out.splitlines() if (ROOT / line).is_file()]


def head(skill):
    text = (SKILLS / skill / "SKILL.md").read_text("utf-8")
    return dict(line.split(": ", 1) for line in text.split("---")[1].strip().splitlines())


def test_versions_and_names():
    plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text("utf-8"))
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text("utf-8"))
    assert plugin["name"] == "monet" and plugin["version"] == "2.1.0"
    assert market["name"] == "monet" and [(p["name"], p["source"]) for p in market["plugins"]] == [("monet", "./")]


@pytest.mark.parametrize("skill", ["edit", "layers", "upscale"])
def test_small_commands_are_only_for_the_user(skill):
    h = head(skill)
    assert h["name"] == skill and h["disable-model-invocation"] == "true" and h["argument-hint"]
    body = (SKILLS / skill / "SKILL.md").read_text("utf-8")
    assert f'Invoke the skill monet:monet with the arguments "{skill}: $ARGUMENTS"' in body


def test_main_skill_can_start_by_itself():
    h = head("monet")
    assert h["name"] == "monet" and "disable-model-invocation" not in h and "Not for" in h["description"]


def test_skill_is_short():
    assert len(TEXTS[0].read_text("utf-8").splitlines()) <= 200 and len(TEXTS) == 6


def commands():
    """All lines in code blocks that start with `monet`."""
    for file in TEXTS:
        for block in re.findall(r"```\n(.*?)```", file.read_text("utf-8"), re.S):
            for line in block.splitlines():
                if line.startswith("monet "):
                    yield pytest.param(line, id=f"{file.stem}: {line[:40]}")


@pytest.mark.parametrize("line", list(commands()))
def test_every_command_in_the_text_works(line):
    """Each example is complete. Only the folder is left out, because the text says once that it belongs to every command."""
    parser().parse_args([*shlex.split(line)[1:], "--monet", "x"])


def test_every_option_in_the_text_exists():
    known = {o for c in parser()._subparsers._group_actions[0].choices.values() for a in c._actions for o in a.option_strings}
    for file in TEXTS:
        used = set(re.findall(r"`(--[a-z-]+)", file.read_text("utf-8")))
        assert used - known - {"--data"} == set(), file.name


def test_every_command_is_explained():
    text = "\n".join(f.read_text("utf-8") for f in TEXTS)
    for name in parser()._subparsers._group_actions[0].choices:
        assert re.search(rf"(monet|`){name}\b|monet {name}\b", text), name


def test_references_that_are_named_exist():
    for name in re.findall(r"references/([\w-]+\.md)", TEXTS[0].read_text("utf-8")):
        assert (SKILLS / "monet" / "references" / name).is_file(), name


def test_no_pictures_or_local_paths():
    for f in files():
        assert f.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".psd", ".env"}, f
        text = f.read_text("utf-8")
        assert not re.search(r"[A-Z]:[\\/]+(Users|Work)\b", text) or f.name == "test_plugin.py", f
        assert not re.search(r"AIza[0-9A-Za-z_-]{30}", text), f


@pytest.mark.parametrize("file", ["README.md", "skills/monet/references/setup.md"])
def test_privacy_note_is_complete(file):
    text = (ROOT / file).read_text("utf-8").split("## What goes to Google")[1].split("\n## ")[0]
    for word in ("view", "brief", "sketch", "reference", "mask", "marked copy", "version", "upscale"):
        assert word in text, word


def test_exit_codes_are_explained():
    rows = re.findall(r"^\| (\d) \|", TEXTS[0].read_text("utf-8"), re.M)
    assert rows == ["0", "1", "2", "3", "4", "5"]
