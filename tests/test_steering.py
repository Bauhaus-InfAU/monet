import pytest
from conftest import draw_house

from monetlib.errors import MonetError
from monetlib.images import from_bytes, load
from monetlib.store import ImageFolder, default_version


def put(folder, id=None, operation="make", parent=None, size=(1752, 2336), **values):
    """A finished version without calling anyone."""
    id = folder.reserve(operation, parent=parent, size="4K")
    draw_house(size).save(folder.file(id))
    folder.save_recipe(id, {"state": "done", "view": "view.png", "note": "", **values})
    return id


def test_adjust_starts_from_the_chosen_image(pond, google, monet_run):
    put(pond)
    client = google()
    code, out = monet_run("make", "--image", "pond", "--version", "v1", "--text", "Task: Warmer evening light.", "--count", 1)
    assert code == 0 and out["images"][0]["id"] == "v2"
    r = pond.recipe("v2")
    assert r["parent"] == "v1" and r["adjusted"] is True and r["view"] == "view.png"
    assert from_bytes(pond.sent(r["inputs"][0]["file"])).tobytes() == load(pond.file("v1")).tobytes()
    text = client.last["input"][-1]["text"]
    assert text.startswith("Image 1 is the finished picture.") and text.endswith("\n\nTask: Warmer evening light.")
    assert "photograph" not in text         # the brief of the image is not sent
    assert "**v2:** v1, Task: Warmer evening light." in pond.brief_file.read_text("utf-8")


def test_adjusting_needs_a_text(pond, google, monet_run):
    put(pond)
    client = google()
    code, out = monet_run("make", "--image", "pond", "--version", "v1")
    assert code == 2 and "--text" in out["error"] and client.calls == 0


def test_text_without_version_is_refused(pond, google, monet_run):
    client = google()
    assert monet_run("make", "--image", "pond", "--text", "warmer")[0] == 2 and client.calls == 0


def test_second_adjustment_is_pointed_to_the_first_source(pond, google, monet_run):
    put(pond)
    put(pond, parent="v1", adjusted=True)
    put(pond, operation="edit", parent="v2")
    client = google()
    for id in ("v2", "v3"):
        code, out = monet_run("make", "--image", "pond", "--version", id, "--text", "x")
        assert code == 2 and "v1" in out["error"] and client.calls == 0
    assert monet_run("make", "--image", "pond", "--version", "v2", "--text", "x", "--count", 1, "--allow-second-adjustment")[0] == 0


def test_adjusting_an_edit_is_fine(pond, google, monet_run):
    put(pond)
    put(pond, operation="edit", parent="v1")
    google()
    assert monet_run("make", "--image", "pond", "--version", "v2", "--text", "x", "--count", 1)[0] == 0


def test_enlarged_image_cannot_be_adjusted(pond, google, monet_run):
    put(pond)
    put(pond, operation="enlarge", parent="v1")
    put(pond, operation="edit", parent="v1_4k")
    client = google()
    for id in ("v1_4k", "v2"):
        code, out = monet_run("make", "--image", "pond", "--version", id, "--text", "x")
        assert code == 2 and "v1 " in out["error"] and client.calls == 0


def test_adjustment_can_be_made_again(pond, google, monet_run):
    put(pond)
    google()
    monet_run("make", "--image", "pond", "--version", "v1", "--text", "x", "--count", 1)
    google()
    assert monet_run("again", "--image", "pond", "--version", "v2")[0] == 0
    assert pond.recipe("v3")["parent"] == "v1" and pond.recipe("v3")["adjusted"] is True


def test_branch_remembers_its_parent(pond, monet, monet_run):
    put(pond)
    code, out = monet_run("branch", "--image", "pond", "--to", "Evening", "--version", "v1")
    new = ImageFolder.open(monet, "pond_evening")
    assert code == 0 and out["image"] == "pond_evening"
    assert new.info()["branched_from"] == {"image": "pond", "version": "v1"} and new.brief() == pond.brief()
    assert load(new.path / "view.png").tobytes() == load(pond.path / "view.png").tobytes()
    assert "**v1" not in new.brief_file.read_text("utf-8") and new.reserve("make") == "v1"


def test_branch_takes_the_view_of_its_version(pond, monet, tmp_path, monet_run):
    put(pond)
    draw_house((1600, 900)).save(tmp_path / "n.png")
    pond.add_view(tmp_path / "n.png")
    monet_run("branch", "--image", "pond", "--to", "old", "--version", "v1")
    monet_run("branch", "--image", "pond", "--to", "pond_new")
    assert load(monet / "pond_old" / "view.png").size == (1500, 2000)
    assert load(monet / "pond_new" / "view.png").size == (1600, 900)


def test_branch_without_view_keeps_the_proportion(monet, monet_run):
    monet_run("new", "--image", "tree", "--ratio", "1:1")
    assert monet_run("branch", "--image", "tree", "--to", "winter")[0] == 0
    assert ImageFolder.open(monet, "tree_winter").info()["ratio"] == "1:1"


def test_marks(pond, monet_run):
    put(pond)
    assert monet_run("mark", "--image", "pond", "--version", "v1", "--rejected", "the space got shorter")[0] == 0
    assert "Rejected: the space got shorter" in pond.brief_file.read_text("utf-8")
    monet_run("mark", "--image", "pond", "--version", "v1", "--favourite")
    assert "Favourite" in (t := pond.brief_file.read_text("utf-8")) and "Rejected" not in t
    monet_run("mark", "--image", "pond", "--version", "v1", "--clear")
    assert "Favourite" not in pond.brief_file.read_text("utf-8")


def test_default_version(pond):
    with pytest.raises(MonetError):
        default_version(pond)
    for _ in range(3):
        put(pond)
    put(pond, operation="enlarge", parent="v3")
    assert default_version(pond) == "v3"
    pond.set_status("v3", "rejected")
    assert default_version(pond) == "v2"
    pond.set_status("v1", "favourite")
    pond.set_status("v2", "favourite")
    assert default_version(pond) == "v2"


def test_rename_changes_everything(pond, monet, monet_run):
    put(pond)
    put(pond, operation="enlarge", parent="v1")
    monet_run("branch", "--image", "pond", "--to", "evening", "--version", "v1")
    assert monet_run("rename", "--image", "pond", "--to", "Lake")[1]["image"] == "lake"
    lake = ImageFolder.open(monet, "lake")
    assert (monet / "lake" / "lake_v1.png").exists() and (monet / "lake" / "lake_v1_4k.png").exists()
    assert not (monet / "pond").exists() and lake.recipe("v1")["image"] == "lake" and lake.info()["name"] == "lake"
    assert ImageFolder.open(monet, "pond_evening").info()["branched_from"]["image"] == "lake"
    assert lake.reserve("make") == "v2"


def test_rename_to_existing_name_changes_nothing(pond, monet, monet_run):
    put(pond)
    monet_run("new", "--image", "lake")
    for name in ("lake", "pond", "results", "???"):
        assert monet_run("rename", "--image", "pond", "--to", name)[0] == 2
    assert (monet / "pond" / "pond_v1.png").exists() and not list((monet / "lake").glob("*.png"))


def test_blocked_rename_is_undone(pond, monet, monet_run, monkeypatch):
    """A picture that is open in Photoshop cannot be renamed on Windows."""
    import os
    put(pond)
    put(pond)
    real = os.rename

    def rename(a, b, **k):
        if str(a).endswith("pond_v2.png"):
            raise PermissionError(13, "in use")
        return real(a, b, **k)
    monkeypatch.setattr(os, "rename", rename)
    code, out = monet_run("rename", "--image", "pond", "--to", "lake")
    assert code == 2 and "open" in out["error"] and not (monet / "lake").exists()
    assert (monet / "pond" / "pond_v1.png").exists() and pond.recipe("v1")["image"] == "pond"


def test_no_rename_during_a_run(pond, monet_run):
    pond.reserve("make")
    code, out = monet_run("rename", "--image", "pond", "--to", "lake")
    assert code == 2 and "v1" in out["error"] and pond.path.exists()


def test_list(pond, monet, monet_run):
    for old in ("prompts", "results"):
        (monet / old).mkdir()
    put(pond)
    put(pond, operation="edit", parent="v1", note="without the bench")
    pond.save_recipe(pond.reserve("make"), {"state": "failed"})
    monet_run("mark", "--image", "pond", "--version", "v1", "--favourite")
    (image,) = monet_run("list")[1]["images"]
    assert image["name"] == "pond" and image["default"] == "v1" and image["view"] == "view.png"
    assert [v["id"] for v in image["versions"]] == ["v1", "v2"]
    assert image["versions"][1] == {"id": "v2", "operation": "edit", "parent": "v1", "note": "without the bench", "status": ""}
