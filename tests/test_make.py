import os
import shutil
import time

import pytest
from conftest import draw_house

from monetlib.images import load
from monetlib.store import ImageFolder


def test_make_two_variants(pond, google, monet_run):
    client = google()
    code, out = monet_run("make", "--image", "pond", "--note", "first try")
    assert code == 0 and client.calls == 2 and [i["id"] for i in out["images"]] == ["v1", "v2"]
    assert (pond.path / "pond_v1.png").exists() and (pond.path / "pond_v2.png").exists()
    r = pond.recipe("v1")
    assert r["state"] == "done" and r["view"] == "view.png" and r["cost"] > 0 and r["model"] == "gemini-nano-banana-3"
    assert r["text"].endswith("Task: Turn image 1 into a photograph.") and r["inputs"][0]["role"] == "view"
    assert all((pond.work / "sent" / i["file"]).exists() for i in r["inputs"])
    assert out["cost"] == pytest.approx(2 * r["cost"])
    assert "- **v2:** from the view, first try" in pond.brief_file.read_text("utf-8")


def test_request(pond, google, monet_run):
    client = google()
    monet_run("make", "--image", "pond", "--count", 1)
    assert client.last["response_format"] == {"type": "image", "mime_type": "image/png", "image_size": "2K", "aspect_ratio": "3:4"}
    assert [p["type"] for p in client.last["input"]] == ["image", "text"]


def test_large_view_is_sent_smaller_but_kept(monet, tmp_path, google, monet_run):
    draw_house((3000, 4000)).save(tmp_path / "big.png")
    monet_run("new", "--image", "big", "--view", tmp_path / "big.png")
    f = ImageFolder(monet, "big")
    f.set_brief("Task: x")
    google()
    monet_run("make", "--image", "big", "--count", 1)
    assert load(f.work / "sent" / f.recipe("v1")["inputs"][0]["file"]).size == (1536, 2048)
    assert load(f.path / "view.png").size == (3000, 4000)


def test_result_is_cropped_back_to_the_view(monet, tmp_path, google, monet_run):
    draw_house((1000, 700)).save(tmp_path / "wide.png")
    monet_run("new", "--image", "wide", "--view", tmp_path / "wide.png")
    f = ImageFolder(monet, "wide")
    f.set_brief("Task: x")
    client = google()
    monet_run("make", "--image", "wide", "--count", 1)
    assert client.last["response_format"]["aspect_ratio"] == "3:2"
    assert load(f.path / "wide_v1.png").size == (2377, 1664)


def test_without_view(monet, google, monet_run):
    monet_run("new", "--image", "tree", "--ratio", "1:1")
    f = ImageFolder(monet, "tree")
    f.set_brief("Task: A tree.")
    client = google()
    code, _ = monet_run("make", "--image", "tree", "--count", 1)
    assert code == 0 and client.last["response_format"]["aspect_ratio"] == "1:1"
    assert client.last["input"] == [{"type": "text", "text": "Task: A tree."}]
    assert "**v1:** from the brief" in f.brief_file.read_text("utf-8")


def test_failure_keeps_earlier_images(pond, google, monet_run):
    client = google(error=ConnectionError("gone"), fail_on=2)
    code, out = monet_run("make", "--image", "pond", "--count", 3)
    assert code == 4 and client.calls == 2 and "connection" in out["error"]
    assert [i["id"] for i in out["images"]] == ["v1"] and (pond.path / "pond_v1.png").exists()
    assert pond.recipe("v1")["state"] == "done" and pond.recipe("v2")["state"] == "failed"
    assert "connection" in pond.recipe("v2")["error"] and pond.reserve("make") == "v3"


def test_five_images_need_a_yes(pond, google, monet_run):
    client = google()
    code, out = monet_run("make", "--image", "pond", "--count", 5)
    assert code == 3 and client.calls == 0 and pond.recipes() == [] and out["estimate"] == pytest.approx(0.35)
    assert monet_run("make", "--image", "pond", "--count", 5, "--approved", "0.35")[0] == 0 and client.calls == 5


def test_empty_brief_costs_nothing(folder, google, monet_run):
    client = google()
    assert monet_run("make", "--image", "pond")[0] == 2 and client.calls == 0 and folder.recipes() == []


@pytest.mark.parametrize("count", [0, -1])
def test_senseless_count(pond, google, monet_run, count):
    client = google()
    assert monet_run("make", "--image", "pond", "--count", count)[0] == 2 and client.calls == 0


def test_estimate_sends_nothing(pond, google, monet_run):
    client = google()
    code, out = monet_run("make", "--image", "pond", "--count", 5, "--estimate")
    assert code == 0 and out["estimate"] == pytest.approx(0.35) and out["inputs"] == ["view"] and "Task:" in out["text"]
    assert client.calls == 0 and pond.recipes() == []
    assert "35 cents" in out["next"] and "Make: 5 images at 2K" in out["next"]


def test_key_missing_names_the_places(pond, monet_run):
    code, out = monet_run("make", "--image", "pond")
    assert code == 2 and ".env" in out["error"] and "https://aistudio.google.com/apikey" in out["error"]
    assert pond.recipes() == []


def test_sketch_is_sent_second(pond, tmp_path, google, monet_run):
    draw_house((750, 1000)).save(tmp_path / "marks.png")
    client = google()
    assert monet_run("make", "--image", "pond", "--count", 1, "--sketch", tmp_path / "marks.png")[0] == 0
    assert [i["role"] for i in pond.recipe("v1")["inputs"]] == ["view", "sketch"]
    assert "Image 2 is a copy of image 1 with marks." in client.last["input"][-1]["text"]


def test_again_needs_only_the_folder(pond, tmp_path, view_file, google, monet_run):
    first = google()
    monet_run("make", "--image", "pond", "--count", 1)
    other = tmp_path / "elsewhere"
    other.mkdir()
    shutil.move(pond.path, other / "pond")
    view_file.unlink()
    ImageFolder(other, "pond").set_brief("Task: Something else by now.")
    second = google()
    code, out = monet_run("again", "--image", "pond", "--version", "v1", at=other)
    assert code == 0 and out["images"][0]["id"] == "v2" and second.last == first.last
    assert "same recipe as v1" in ImageFolder(other, "pond").recipe("v2")["note"]


def test_new_capture_is_used_from_then_on(pond, tmp_path, google, monet_run):
    google()
    monet_run("make", "--image", "pond", "--count", 1)
    draw_house((1600, 900)).save(tmp_path / "new.png")
    assert monet_run("set-view", "--image", "pond", "--view", tmp_path / "new.png")[1]["view"] == "view_2.png"
    client = google()
    monet_run("make", "--image", "pond", "--count", 1)
    assert pond.recipe("v1")["view"] == "view.png" and pond.recipe("v2")["view"] == "view_2.png"
    assert client.last["response_format"]["aspect_ratio"] == "16:9"


def test_import_keeps_old_number(monet, tmp_path, monet_run):
    draw_house().save(tmp_path / "old.png")
    code, out = monet_run("new", "--image", "rain", "--import", tmp_path / "old.png", "--as", "v7", "--start-after", 10)
    f = ImageFolder(monet, "rain")
    assert code == 0 and (f.path / "rain_v7.png").exists() and f.recipe("v7")["operation"] == "import"
    assert f.reserve("make") == "v11"


def test_failed_import_leaves_no_folder(monet, monet_run):
    assert monet_run("new", "--image", "rain", "--import", "missing.png")[0] == 2 and not (monet / "rain").exists()


def test_latest_reports_age_and_rivals(tmp_path, monet_run):
    for n, (d, name, hours) in enumerate((("a", "old.png", 50), ("a", "new.png", 30), ("b", "x.jpg", 40), ("c", "notes.txt", 1))):
        p = tmp_path / d / name
        p.parent.mkdir(exist_ok=True)
        p.write_bytes(b"x")
        os.utime(p, (time.time() - hours * 3600 - 60,) * 2)
    code, out = monet_run("latest", "--folder", tmp_path / "a", "--folder", tmp_path / "b", "--folder", tmp_path / "c")
    assert out == {"file": str(tmp_path / "a" / "new.png"), "hours": 30, "folders_with_pictures": 2}


def test_latest_without_pictures(tmp_path, monet_run):
    assert monet_run("latest", "--folder", tmp_path / "nothing")[0] == 2
