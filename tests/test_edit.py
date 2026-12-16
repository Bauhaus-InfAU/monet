import numpy as np
import pytest
from conftest import draw_house
from PIL import Image

from monetlib import edit
from monetlib.errors import MonetError
from monetlib.images import from_bytes, load, png_bytes

RED = (255, 0, 0)
CENTRE = [[(.4, .4), (.6, .4), (.6, .6), (.4, .6)]]


def square(size, l, t, r, b):
    return Image.fromarray(np.pad(np.full((b - t, r - l), 255, np.uint8), ((t, size[1] - b), (l, size[0] - r))))


def red(sent, n):
    """Google's answer: everything red, in the size of the picture that was sent."""
    import base64
    return Image.new("RGB", from_bytes(base64.b64decode(sent["input"][0]["data"])).size, RED)


@pytest.fixture
def version(pond):
    """The pond with a finished v1 of a given size."""
    def use(size=(1664, 2496), id="v1"):
        operation = "upscale" if "_" in id else "make"
        pond.reserve(operation, parent="v1", size="4K")
        draw_house(size).save(pond.file(id))
        pond.save_recipe(id, {"state": "done", "view": "view.png"})
        return pond
    return use


def test_outside_the_mask_nothing_changes():
    original = draw_house((600, 800))
    m = edit.mask(original.size, CENTRE)
    out = np.asarray(edit.put_back(original, Image.new("RGB", original.size, RED), m))
    outside = np.asarray(m) == 0
    assert outside.any() and (out[outside] == np.asarray(original)[outside]).all()
    assert tuple(out[400, 300]) == RED


def test_mask_at_the_border_has_no_soft_edge_there():
    original = draw_house((600, 800))
    m = edit.mask(original.size, [[(0, 0), (.25, 0), (.25, 1), (0, 1)]])
    out = edit.put_back(original, Image.new("RGB", original.size, RED), m)
    assert out.getpixel((0, 400)) == RED and out.getpixel((0, 0)) == RED


def test_several_shapes():
    m = np.asarray(edit.mask((100, 100), [[(0, 0), (.2, 0), (.2, .2)], [(.8, .8), (1, .8), (1, 1)]]))
    assert set(np.unique(m)) == {0, 255} and m[5, 15] == 255 and m[85, 95] == 255 and m[50, 50] == 0


@pytest.mark.parametrize("shape", [[(0, 0), (1, 1)], [(0, 0), (1.4, 0), (1, 1)]])
def test_senseless_shapes(shape):
    with pytest.raises(MonetError):
        edit.mask((100, 100), [shape])


def test_2k_picture_is_sent_whole():
    size = (1664, 2496)
    assert edit.crop_box(square(size, 800, 800, 900, 900)) == (0, 0, *size)


@pytest.mark.parametrize("area", [(1000, 2000, 1300, 2300), (0, 0, 300, 300), (3400, 4600, 3504, 4672), (1000, 2000, 1010, 2010)])
def test_large_picture_is_cut(area):
    l, t, r, b = edit.crop_box(square((3504, 4672), *area))
    assert (r - l) * (b - t) <= 2048 * 2048 and r - l >= 512 and b - t >= 512
    assert 0 <= l <= area[0] and 0 <= t <= area[1] and area[2] <= r <= 3504 and area[3] <= b <= 4672


def test_thin_strip_is_not_flatter_than_the_model_allows():
    l, t, r, b = edit.crop_box(square((9344, 7008), 0, 3500, 9344, 3510))
    assert (r - l) / (b - t) <= 8


def test_edit_request(version, google, monet_run):
    pond = version()
    code, out = monet_run("mask", "--image", "pond", "--version", "v1", "--shape", "0.4,0.4 0.6,0.4 0.6,0.6 0.4,0.6")
    assert code == 0 and load(out["preview"]).size[0] > 0
    client = google(picture=red)
    code, answer = monet_run("edit", "--image", "pond", "--version", "v1", "--mask", out["mask"], "--text", "A bench stands here.",
                             "--note", "with a bench")
    assert code == 0 and answer["images"][0]["id"] == "v2" and client.calls == 1
    base, m, text = client.last["input"]
    assert base["annotations"][0]["reference_type"] == "base_image" and m["annotations"][0]["reference_type"] == "mask"
    assert text["text"] == "A bench stands here." and "aspect_ratio" not in client.last["response_format"]
    result, before = np.asarray(load(pond.file("v2"))), np.asarray(load(pond.file("v1")))
    assert result.shape == before.shape and (result[0:900] == before[0:900]).all() and tuple(result[1248, 832]) == RED
    r = pond.recipe("v2")
    assert r["parent"] == "v1" and r["operation"] == "edit" and r["view"] == "view.png"
    assert "- **v2:** v1, with a bench" in pond.brief_file.read_text("utf-8")


def test_edit_of_4k_stays_4k_and_is_exact(version, google, monet_run, tmp_path):
    pond = version((3504, 4672), "v1_4k")
    square((3504, 4672), 1000, 2000, 1300, 2300).save(tmp_path / "m.png")
    client = google(picture=red)
    assert monet_run("edit", "--image", "pond", "--version", "v1_4k", "--mask", tmp_path / "m.png", "--text", "x")[0] == 0
    sizes = [from_bytes(pond.sent(i["file"])).size for i in pond.recipe("v2")["inputs"]]
    assert sizes[0] == sizes[1] and sizes[0][0] < 3504
    out = load(pond.file("v2"))
    assert out.size == (3504, 4672) and out.getpixel((1150, 2150)) == RED
    a, b = np.asarray(out), np.asarray(load(pond.file("v1_4k")))
    changed = (a != b).any(axis=2).nonzero()
    assert changed[0].min() >= 2000 and changed[0].max() < 2300 and changed[1].min() >= 1000 and changed[1].max() < 1300


def test_odd_proportion_comes_back_in_place(version, google, monet_run, tmp_path):
    """1000 x 700 is widened for the model. The answer has another size than what was sent."""
    pond = version((1000, 700))
    square((1000, 700), 100, 300, 300, 500).save(tmp_path / "m.png")

    def same_but_larger(sent, n):
        import base64
        i = from_bytes(base64.b64decode(sent["input"][0]["data"]))
        return i.resize((i.width * 2, i.height * 2))
    google(picture=same_but_larger)
    assert monet_run("edit", "--image", "pond", "--version", "v1", "--mask", tmp_path / "m.png", "--text", "x")[0] == 0
    a, b = (np.asarray(load(pond.file(v)), int) for v in ("v2", "v1"))
    assert a.shape == b.shape and np.abs(a - b).mean() < 1.5        # nothing moved


@pytest.mark.parametrize("m, says", [(Image.new("L", (1664, 2496), 0), "empty"), (Image.new("L", (1664, 2496), 255), "whole picture"),
                                     (Image.new("L", (500, 500), 255), "size")])
def test_useless_masks_cost_nothing(version, google, monet_run, tmp_path, m, says):
    pond = version()
    m.save(tmp_path / "m.png")
    client = google()
    code, out = monet_run("edit", "--image", "pond", "--version", "v1", "--mask", tmp_path / "m.png", "--text", "x")
    assert code == 2 and says in out["error"] and client.calls == 0 and len(pond.recipes()) == 1


def test_empty_text_costs_nothing(version, google, monet_run, tmp_path):
    version()
    square((1664, 2496), 100, 300, 300, 500).save(tmp_path / "m.png")
    client = google()
    assert monet_run("edit", "--image", "pond", "--version", "v1", "--mask", tmp_path / "m.png", "--text", " ")[0] == 2
    assert client.calls == 0


def test_references_in_an_edit_are_counted_after_the_mask(version, google, monet_run, tmp_path):
    from monetlib import refs
    pond = version()
    draw_house().save(tmp_path / "p.png")
    refs.add(pond.path.parent, tmp_path / "p.png", "trolley", "object", (0, 0, 1, 1), [], "")
    square((1664, 2496), 100, 300, 300, 500).save(tmp_path / "m.png")
    client = google(picture=red)
    monet_run("edit", "--image", "pond", "--version", "v1", "--mask", tmp_path / "m.png", "--text", "A trolley stands here.",
              "--ref", "object=trolley:the trolley")
    assert client.last["input"][-1]["text"].startswith("Image 3 shows the shape of the trolley.")
    assert client.last["input"][-1]["text"].endswith("\n\nA trolley stands here.")


def test_edit_can_be_sent_again(version, google, monet_run, tmp_path):
    pond = version((3504, 4672), "v1_4k")
    square((3504, 4672), 1000, 2000, 1300, 2300).save(tmp_path / "m.png")
    first = google(picture=red)
    monet_run("edit", "--image", "pond", "--version", "v1_4k", "--mask", tmp_path / "m.png", "--text", "x")
    (tmp_path / "m.png").unlink()
    second = google(picture=red)
    code, out = monet_run("again", "--image", "pond", "--version", "v2")
    assert code == 0 and second.last == first.last and out["images"][0]["id"] == "v3"
    assert pond.file("v3").read_bytes() == pond.file("v2").read_bytes() and pond.recipe("v3")["parent"] == "v1_4k"


def test_failed_version_cannot_be_edited(pond, google, monet_run, tmp_path):
    google(error=ConnectionError("gone"))
    monet_run("make", "--image", "pond", "--count", 1)
    code, out = monet_run("mask", "--image", "pond", "--version", "v1", "--shape", "0,0 1,0 1,1")
    assert code == 2 and "v1" in out["error"]
