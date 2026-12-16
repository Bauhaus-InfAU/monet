"""Whatever happens after Google delivered: the picture is kept, and nobody is told to pay again."""
import os

import pytest
from conftest import draw_house
from test_steering import put

from monetlib import images, store
from monetlib.images import from_bytes, load


def blocked(monkeypatch, name, times):
    """Windows refuses to replace files with this in their name, the given number of times."""
    real, left = os.replace, [times]

    def replace(a, b, **k):
        if name in str(b) and left[0] > 0:
            left[0] -= 1
            raise PermissionError(13, "in use")
        return real(a, b, **k)
    monkeypatch.setattr(os, "replace", replace)
    monkeypatch.setattr(images, "PAUSE", 0)


def test_picture_that_is_blocked_for_a_moment_is_saved(pond, google, monet_run, monkeypatch):
    blocked(monkeypatch, "pond_v1.png", 3)
    google()
    assert monet_run("make", "--image", "pond", "--count", 1)[0] == 0 and (pond.path / "pond_v1.png").exists()


def test_paid_picture_is_kept_when_saving_fails(pond, google, monet_run, monkeypatch):
    blocked(monkeypatch, "pond_v2.png", 1000)
    client = google()
    code, out = monet_run("make", "--image", "pond", "--count", 3)
    assert code == 5 and client.calls == 2                          # stops instead of going on
    assert [i["id"] for i in out["images"]] == ["v1"] and out["cost"] > out["images"][0]["cost"]
    (kept,) = out["kept"]
    assert load(kept).size == (1752, 2336) and "v2" in out["error"] and "paid" in out["error"]
    assert pond.recipe("v2")["state"] == "unsaved" and pond.recipe("v2")["cost"] > 0


def test_nothing_is_left_over_after_a_good_run(pond, google, monet_run):
    google()
    monet_run("make", "--image", "pond", "--count", 1)
    assert not list(pond.work.glob("*raw*"))


def test_strange_usage_data_does_not_lose_the_picture(pond, google, monet_run, monkeypatch):
    from monetlib import api

    def broken(*a):
        raise TypeError("tokens changed")
    monkeypatch.setattr(api, "actual", broken)
    google()
    code, out = monet_run("make", "--image", "pond", "--count", 1)
    assert code == 0 and (pond.path / "pond_v1.png").exists() and out["cost"] == pytest.approx(0.07, abs=0.01)


@pytest.mark.parametrize("command", ["make", "upscale", "layers"])
def test_blocked_brief_is_only_a_warning(pond, google, monet_run, monkeypatch, command):
    put(pond)
    blocked(monkeypatch, "brief.md", 1000)
    client = google(images=1, picture=lambda sent, n: draw_house((3504, 4672) if command == "upscale" else (1752, 2336)))
    more = {"make": ("--count", 2), "upscale": ("--approved", 1), "layers": ("--mode", "extract", "--layer", "a=b")}[command]
    code, out = monet_run(command, "--image", "pond", *more)
    assert code == 0 and client.calls == (2 if command == "make" else 1) and "history" in out["warning"]


def test_layers_are_kept_when_saving_fails(pond, google, monet_run, monkeypatch):
    put(pond)
    blocked(monkeypatch, "1_a.png", 1000)
    google(images=1)
    code, out = monet_run("layers", "--image", "pond", "--mode", "extract", "--layer", "a=b")
    assert code == 5 and len(out["kept"]) == 1 and pond.recipe("layers_v1")["state"] == "unsaved"


def test_a_file_of_the_user_is_never_replaced(pond, google, monet_run):
    put(pond)
    mine = pond.path / "pond_v1_4k.png"
    draw_house((300, 400)).save(mine)
    before = mine.read_bytes()
    (pond.path / "layers_v1").mkdir()
    google(picture=lambda sent, n: draw_house((3504, 4672)))
    code, out = monet_run("upscale", "--image", "pond", "--approved", 1)
    assert code == 0 and out["images"][0]["id"] == "v1_4k_2" and mine.read_bytes() == before
    assert pond.reserve("layers", parent="v1") == "layers_v1_2"


def test_file_that_appears_during_the_call_is_not_replaced(pond, google, monet_run):
    def picture(sent, n):
        (pond.path / "pond_v1.png").write_bytes(b"mine")
        return draw_house((1752, 2336))
    google(picture=picture)
    code, out = monet_run("make", "--image", "pond", "--count", 1)
    assert code == 5 and out["kept"] and (pond.path / "pond_v1.png").read_bytes() == b"mine"


def test_list_shows_unfinished_versions(pond, google, monet_run):
    google(error=ConnectionError("gone"))
    monet_run("make", "--image", "pond", "--count", 1)
    pond.reserve("make")
    (image,) = monet_run("list")[1]["images"]
    assert [(v["id"], v["state"]) for v in image["unfinished"]] == [("v1", "failed"), ("v2", "running")]


def test_unexpected_fault_is_still_json(pond, monet_run, monkeypatch):
    from monetlib import actions

    def broken(*a):
        raise ValueError("odd")
    monkeypatch.setattr(actions, "list_images", broken)
    code, out = monet_run("list")
    assert code == 1 and "odd" in out["error"]


def test_lost_connection_may_have_cost_something(pond, google, monet_run):
    google(error=ConnectionError("gone"))
    assert "may have been charged" in monet_run("make", "--image", "pond", "--count", 1)[1]["error"]


def test_thin_mask_has_an_effect(tmp_path):
    from PIL import Image

    from monetlib import edit
    original = draw_house((1752, 2336))
    m = edit.mask(original.size, [[(.2, .5), (.8, .5), (.8, .5017), (.2, .5017)]])
    out = edit.put_back(original, Image.new("RGB", original.size, (255, 0, 0)), m)
    assert out.getpixel((900, 1170)) == (255, 0, 0)


def test_system_error_before_the_next_call_still_lists_what_was_paid(pond, google, monet_run, monkeypatch):
    real, calls = store.ImageFolder.reserve, []

    def reserve(self, *a, **k):
        calls.append(1)
        if len(calls) == 2:
            raise OSError("disk full")
        return real(self, *a, **k)
    monkeypatch.setattr(store.ImageFolder, "reserve", reserve)
    google()
    code, out = monet_run("make", "--image", "pond", "--count", 2)
    assert code == 5 and [i["id"] for i in out["images"]] == ["v1"] and "disk full" in out["error"]
