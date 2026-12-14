import base64
import io
import socket
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from PIL import Image, ImageDraw

SCRIPTS = Path(__file__).parents[1] / "skills" / "monet" / "scripts"
sys.path.insert(0, str(SCRIPTS))


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    """No test reaches the internet, a real key or the real home folder."""
    def refuse(*a, **k):
        raise AssertionError("A test tried to go online")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    home = tmp_path / "home"
    home.mkdir()
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))


def draw_house(size=(800, 600)):
    w, h = size
    img = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(img)
    line = max(1, w // 200)
    d.rectangle((w // 4, h // 4, w * 3 // 4, h * 3 // 4), fill=(190, 190, 190), outline=(30, 30, 30), width=line)
    for x in (w * 3 // 8, w * 9 // 16):
        d.rectangle((x, h * 3 // 8, x + w // 12, h // 2), fill=(50, 60, 80))
    return img


@pytest.fixture
def house():
    return draw_house


@pytest.fixture
def monet(tmp_path):
    p = tmp_path / "Büro Süd" / "monet"
    p.mkdir(parents=True)
    return p


@pytest.fixture
def view_file(tmp_path):
    p = tmp_path / "capture.png"
    draw_house((1500, 2000)).save(p)
    return p


@pytest.fixture
def folder(monet, view_file):
    from monetlib.store import ImageFolder
    return ImageFolder.create(monet, "pond", view=view_file)


SIZES = {"3:4": (1752, 2336), "4:3": (2336, 1752), "3:2": (2496, 1664), "2:3": (1664, 2496), "1:1": (2048, 2048)}


class FakeClient:
    """Stands in for Google: records what was sent and answers with drawn pictures."""

    def __init__(self, images=1, text="", error=None, fail_on=None, picture=None):
        self.images, self.text, self.error, self.fail_on = images, text, error, fail_on
        self.picture = picture or (lambda sent, n: draw_house(SIZES.get(sent["response_format"].get("aspect_ratio"), (1752, 2336))))
        self.sent = []
        self.interactions = self

    @property
    def calls(self):
        return len(self.sent)

    @property
    def last(self):
        return self.sent[-1]

    def create(self, **sent):
        self.sent.append(sent)
        if self.error and (self.fail_on is None or self.fail_on == self.calls):
            raise self.error
        pictures = []
        for n in range(self.images):
            b = io.BytesIO()
            self.picture(sent, n).save(b, "PNG")
            pictures.append(NS(type="image", data=base64.b64encode(b.getvalue()).decode()))
        # one step per picture, as the model does for layers
        steps = [NS(type="thought", content=None)] + [NS(type="model_output", content=[p]) for p in pictures]
        if self.text:
            steps.append(NS(type="model_output", content=[NS(type="text", text=self.text)]))
        usage = {"total_input_tokens": 2000, "total_thought_tokens": 1000,
                 "output_tokens_by_modality": [{"modality": "image", "tokens": 1680 * self.images}, {"modality": "text", "tokens": 9}]}
        return NS(steps=steps, usage=NS(model_dump=lambda mode=None: usage))


@pytest.fixture
def google(monkeypatch):
    """Puts a FakeClient in place of Google. Use google(images=0) to change how it behaves."""
    from monetlib import actions

    def use(**behaviour):
        fake = FakeClient(**behaviour)
        monkeypatch.setattr(actions, "connect", lambda monet: fake)
        return fake
    return use


@pytest.fixture
def monet_run(monet, capsys):
    """Runs a command as Claude does. Returns the exit code and the JSON of the last line."""
    import json

    from monetlib.cli import main

    def call(command, *args, at=monet):
        capsys.readouterr()
        code = main([command, "--monet", str(at), *map(str, args)])
        return code, json.loads(capsys.readouterr().out.splitlines()[-1])
    return call


@pytest.fixture
def pond(folder):
    folder.set_brief("Task: Turn image 1 into a photograph.")
    return folder
