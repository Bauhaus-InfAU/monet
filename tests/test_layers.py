import numpy as np
import pytest
from conftest import draw_house
from PIL import Image
from test_steering import put

from monetlib import layers
from monetlib.images import load

SPLIT = ("Decompose this image into 3 separate full-canvas registered layers, from back to front, keeping every element at its EXACT "
         "original pixel coordinates and scale (do not re-center, enlarge, or crop any layer): (1) the clean, fully inpainted background with "
         "all foreground subjects and their shadows removed, (2) the houses, isolated at the exact original position and size on a transparent "
         "background, and (3) the track with the shadow it casts on the path, isolated at the exact original position and size on a transparent background.")
EXTRACT = ("Extract 2 separate full-canvas transparent cutouts from this image, returning one image per object in order: (1) the ladder and "
           "(2) the sacks. Keep each object at its original position, scale, lighting and edge detail on a transparent background.")
GREEN, BLUE = (0, 160, 0), (0, 0, 200)


def blob(size, box, alpha=255, colour=BLUE):
    """A transparent layer with one rectangle, given as fractions."""
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    img.paste((*colour, alpha), tuple(round(v * size[i % 2]) for i, v in enumerate(box)))
    return img


def two_layers(sent, n):
    return Image.new("RGB", (1752, 2336), GREEN) if n == 0 else blob((1752, 2336), (.1 * n, .4, .1 * n + .1, .6))


def names(*which):
    return [x for w in which for x in ("--layer", f"{w}=the {w}")]


def test_split_text():
    assert layers.split_text(["the houses", "the track with the shadow it casts on the path"]) == SPLIT


def test_extract_text():
    assert layers.extract_text(["the ladder", "the sacks"]) == EXTRACT
    assert "object in order: (1) a, (2) b, and (3) c. Keep" in layers.extract_text(["a", "b", "c"])
    assert layers.extract_text(["the ladder"]).startswith("Extract 1 separate full-canvas transparent cutout from this image: the ladder. Keep")


@pytest.mark.parametrize("which", [["a"], list("abcdef"), ["a", "A"]])
def test_split_takes_two_to_five_different_layers(pond, google, monet_run, which):
    put(pond)
    client = google()
    assert monet_run("layers", "--image", "pond", "--mode", "split", *names(*which), "--approved", 5)[0] == 2
    assert client.calls == 0 and len(pond.recipes()) == 1


def test_six_layers_need_a_yes(pond, google, monet_run):
    put(pond)
    client = google()
    code, out = monet_run("layers", "--image", "pond", "--mode", "split", *names(*"abcde"))
    assert code == 3 and out["estimate"] == pytest.approx(.385, abs=.006) and client.calls == 0


def test_split(pond, google, monet_run):
    put(pond)
    client = google(images=3, picture=two_layers)
    code, out = monet_run("layers", "--image", "pond", "--mode", "split", *names("houses", "Track süd"))
    assert code == 0 and out["id"] == "layers_v1" and "warning" not in out
    files = sorted(p.name for p in (pond.path / "layers_v1").iterdir())
    assert files == ["0_background.png", "1_houses.png", "2_track-sued.png"]
    assert Image.open(pond.path / "layers_v1" / "1_houses.png").mode == "RGBA"
    assert client.last["response_format"]["aspect_ratio"] == "3:4" and "background" not in client.last["response_format"]
    assert client.last["generation_config"] == {"thinking_level": "high"}
    r = pond.recipe("layers_v1")
    assert r["parent"] == "v1" and r["state"] == "done" and (pond.work / "layers_v1_sheet.jpg").exists()
    assert (pond.work / "layers_v1_background.png").exists() and not list(pond.work.glob("*raw*"))
    assert "**layers_v1:** v1, split: houses, Track süd" in pond.brief_file.read_text("utf-8")
    assert 0 < out["changed_percent"] < 100


def test_original_background_stays():
    original, redrawn = draw_house((1000, 800)), Image.new("RGB", (1000, 800), GREEN)
    out = layers.clean_background(original, redrawn, [blob((1000, 800), (.4, .4, .6, .6))])
    assert out.getpixel((500, 400)) == GREEN and out.getpixel((401, 400)) == GREEN       # below the object, up to its edge
    beside = np.asarray(out.getpixel((398, 400)), int)
    assert np.abs(beside - GREEN).max() <= 15                                             # fades out beside it
    far = np.s_[:, :350]
    assert (np.asarray(out)[far] == np.asarray(original)[far]).all()


def test_shadows_count_as_part_of_the_object():
    original, redrawn = draw_house((1000, 800)), Image.new("RGB", (1000, 800), GREEN)
    out = layers.clean_background(original, redrawn, [blob((1000, 800), (.4, .4, .6, .6), alpha=40)])
    assert out.getpixel((500, 400)) == GREEN


def test_files_have_the_size_of_the_picture(pond, google, monet_run):
    put(pond, size=(3504, 4672))
    google(images=3, picture=two_layers)
    monet_run("layers", "--image", "pond", "--mode", "split", *names("a", "b"))
    monet_run("layers", "--image", "pond", "--mode", "split", *names("a", "b"), "--canvas", "3000,4000")
    for id, size in (("layers_v1", (3504, 4672)), ("layers_v1_2", (3000, 4000))):
        assert {Image.open(p).size for p in (pond.path / id).iterdir()} == {size}


def test_canvas_with_other_proportions_costs_nothing(pond, google, monet_run):
    put(pond)
    client = google()
    assert monet_run("layers", "--image", "pond", "--mode", "split", *names("a", "b"), "--canvas", "4000,3000")[0] == 2
    assert client.calls == 0


def test_odd_proportions_come_back_in_place(pond, google, monet_run):
    """1000 x 700 is widened to 3:2 for the model, so the layers have to be cut back."""
    put(pond, size=(1000, 700))
    google(images=1, picture=lambda sent, n: blob((2496, 1664), (0, 0, .5, 1)))
    assert monet_run("layers", "--image", "pond", "--mode", "extract", *names("a"))[0] == 0
    img = Image.open(pond.path / "layers_v1" / "1_a.png")
    assert img.size == (1000, 700) and img.getpixel((480, 350))[3] == 255 and img.getpixel((520, 350))[3] == 0


def test_other_number_of_layers_is_kept(pond, google, monet_run):
    put(pond)
    google(images=3, picture=two_layers)
    code, out = monet_run("layers", "--image", "pond", "--mode", "split", *names("a", "b", "c"))
    assert code == 0 and "3 instead of 4" in out["warning"]
    assert sorted(p.name for p in (pond.path / "layers_v1").iterdir()) == ["0_layer.png", "1_layer.png", "2_layer.png"]


def test_layers_that_are_not_cut_out_are_reported(pond, google, monet_run):
    put(pond)
    google(images=2, picture=lambda sent, n: blob((1752, 2336), (0, 0, 0, 0)) if n else draw_house((1752, 2336)))
    code, out = monet_run("layers", "--image", "pond", "--mode", "extract", *names("ladder", "sacks"))
    assert code == 0 and "ladder has no transparent" in out["warning"] and "sacks is empty" in out["warning"]


def test_marked_copy_is_sent_second(pond, tmp_path, google, monet_run):
    put(pond)
    draw_house((876, 1168)).save(tmp_path / "marked.png")
    client = google(images=1, picture=lambda sent, n: blob((1752, 2336), (.1, .1, .2, .2)))
    assert monet_run("layers", "--image", "pond", "--mode", "extract", *names("woman"), "--marked", tmp_path / "marked.png")[0] == 0
    assert [p["type"] for p in client.last["input"]] == ["image", "image", "text"]
    assert client.last["input"][2]["text"].endswith("Image 2 is a copy with a mark that shows which object is meant. "
                                                   "Extract the marked object from image 1, without the mark.")
    assert client.last["response_format"]["background"] == "transparent" and "aspect_ratio" not in client.last["response_format"]


def test_area_is_put_back_in_place(pond, google, monet_run):
    put(pond, size=(3504, 4672))
    google(images=1, picture=lambda sent, n: Image.new("RGBA", (1752, 2336), (*BLUE, 255)))
    assert monet_run("layers", "--image", "pond", "--mode", "extract", *names("a"), "--area", "0.5,0.5,0.25,0.25")[0] == 0
    img = Image.open(pond.path / "layers_v1" / "1_a.png")
    assert img.size == (3504, 4672) and img.getbbox() == (1752, 2336, 2628, 3504)


@pytest.mark.parametrize("option", [("--area", "0,0,.5,.5"), ("--marked", "x.png")])
def test_area_and_mark_are_for_extracting(pond, google, monet_run, option):
    put(pond)
    client = google()
    assert monet_run("layers", "--image", "pond", "--mode", "split", *names("a", "b"), *option)[0] == 2 and client.calls == 0


def test_stack_is_measured():
    size = (100, 100)
    base = Image.new("RGBA", size, (*GREEN, 255))
    flat = layers.stack([base, blob(size, (0, 0, .5, 1))])
    assert flat.mode == "RGB" and flat.getpixel((10, 10)) == BLUE and flat.getpixel((90, 10)) == GREEN
    assert layers.changed_share(flat, flat) == 0
    assert layers.changed_share(flat, Image.new("RGB", size, GREEN)) == pytest.approx(.5)
