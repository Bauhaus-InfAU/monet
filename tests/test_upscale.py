import pytest
from conftest import draw_house
from test_steering import put

from monetlib.images import load
from monetlib.store import ImageFolder


def big(size):
    return lambda sent, n: draw_house(size)


def test_upscale_always_asks(pond, google, monet_run):
    put(pond)
    client = google()
    code, out = monet_run("upscale", "--image", "pond")
    assert code == 3 and out["estimate"] == 0.12 and client.calls == 0 and len(pond.recipes()) == 1


def test_upscale_saves_next_to_the_version(pond, google, monet_run):
    put(pond)
    client = google(picture=big((3504, 4672)))
    code, out = monet_run("upscale", "--image", "pond", "--approved", "0.12")
    assert code == 0 and (pond.path / "pond_v1_4k.png").exists() and out["images"][0]["id"] == "v1_4k"
    r = pond.recipe("v1_4k")
    assert r["parent"] == "v1" and r["size"] == "4K" and "differ" not in r["note"] and r["view"] == "view.png"
    assert len(client.last["input"]) == 1 and client.last["generation_config"] == {"image_config": {"task": "upscale"}}
    assert client.last["response_format"] == {"type": "image", "mime_type": "image/png", "image_size": "4K"}
    assert pond.sent(r["inputs"][0]["file"]) and load(pond.work / "sent" / r["inputs"][0]["file"]).size == (1752, 2336)


def test_8k_costs_more(pond, google, monet_run):
    put(pond)
    google()
    code, out = monet_run("upscale", "--image", "pond", "--size", "8K", "--approved", "0.12")
    assert code == 3 and out["estimate"] == 0.34


def test_8k_needs_a_2k_picture(pond, google, monet_run):
    put(pond, size=(1152, 864))
    client = google()
    code, out = monet_run("upscale", "--image", "pond", "--size", "8K", "--approved", "1")
    assert code == 2 and "2K" in out["error"] and client.calls == 0


def test_upscaled_picture_is_not_upscaled_again(pond, google, monet_run):
    put(pond)
    put(pond, operation="upscale", parent="v1", size=(3504, 4672))
    put(pond, operation="edit", parent="v1_4k", size=(3504, 4672))
    client = google()
    for id in ("v1_4k", "v2"):
        code, out = monet_run("upscale", "--image", "pond", "--version", id, "--size", "8K", "--approved", "1")
        assert code == 2 and "v1 " in out["error"] and "8K" in out["error"] and client.calls == 0


def test_picture_that_is_large_enough_already(pond, google, monet_run):
    put(pond)
    client = google()
    assert monet_run("upscale", "--image", "pond", "--size", "2K")[0] == 2 and client.calls == 0


def test_foreign_picture_gets_its_own_folder(monet, tmp_path, google, monet_run):
    draw_house((1000, 1400)).save(tmp_path / "poster.jpg")
    client = google(picture=big((3344, 4684)))
    args = ("upscale", "--file", tmp_path / "poster.jpg", "--image", "Poster")
    assert monet_run(*args)[0] == 3 and not (monet / "poster").exists()
    assert monet_run(*args, "--approved", "0.12")[0] == 0 and client.calls == 1
    f = ImageFolder.open(monet, "poster")
    assert (f.path / "poster_v1.png").exists() and (f.path / "poster_v1_4k.png").exists() and f.recipe("v1")["operation"] == "import"


def test_small_foreign_picture_to_2k_needs_no_yes(tmp_path, google, monet_run):
    draw_house((700, 500)).save(tmp_path / "p.png")
    google()
    assert monet_run("upscale", "--file", tmp_path / "p.png", "--image", "small", "--size", "2K")[0] == 0


def test_missing_key_leaves_no_folder(monet, tmp_path, monet_run):
    draw_house((700, 500)).save(tmp_path / "p.png")
    assert monet_run("upscale", "--file", tmp_path / "p.png", "--image", "small", "--size", "2K")[0] == 2
    assert not (monet / "small").exists()


def test_result_with_other_proportions_is_reported(pond, google, monet_run):
    put(pond)
    google(picture=big((4096, 4096)))
    code, out = monet_run("upscale", "--image", "pond", "--approved", "0.12")
    assert code == 0 and "proportions differ" in out["warning"] and "proportions differ" in pond.recipe("v1_4k")["note"]
    assert (pond.path / "pond_v1_4k.png").exists()


def test_failed_upscaling_is_on_record(pond, google, monet_run):
    put(pond)
    google(error=ConnectionError("gone"))
    assert monet_run("upscale", "--image", "pond", "--approved", "0.12")[0] == 4
    assert pond.recipe("v1_4k")["state"] == "failed"


def test_picture_enlarged_with_version_2_0_counts_as_upscaled(pond, google, monet_run):
    """Version 2.0.0 called the operation "enlarge"."""
    put(pond)
    put(pond, operation="upscale", parent="v1", size=(3504, 4672))
    pond.save_recipe("v1_4k", {"operation": "enlarge"})
    client = google()
    assert pond.recipe("v1_4k")["operation"] == "upscale"
    assert [r["operation"] for r in pond.recipes()] == ["make", "upscale"]
    code, out = monet_run("upscale", "--image", "pond", "--version", "v1_4k", "--size", "8K", "--approved", "1")
    assert code == 2 and "v1 " in out["error"] and client.calls == 0
