import subprocess
import sys

import pytest
from conftest import SCRIPTS, draw_house

from monetlib.errors import MonetError
from monetlib.store import ImageFolder, list_images, slug


def done(folder, operation="make", **values):
    id = folder.reserve(operation, parent=values.get("parent"))
    folder.save_recipe(id, {"operation": operation, "state": "done", **values})
    return id


def test_slug():
    assert slug("Rain Bay Süd") == "rain-bay-sued"
    assert slug("pond-portrait_evening") == "pond-portrait_evening"
    assert slug("Café  №3 / Straße") == "cafe-3-strasse"


@pytest.mark.parametrize("name", ["results", "Prompts", "_shared", "???", ""])
def test_unusable_names_are_refused(monet, name):
    with pytest.raises(MonetError):
        ImageFolder.create(monet, name)
    assert list(monet.iterdir()) == []


def test_existing_image_is_not_created_again(folder, monet):
    with pytest.raises(MonetError):
        ImageFolder.create(monet, "pond")


def test_create_copies_view(monet, view_file):
    f = ImageFolder.create(monet, "Pond Portrait", view=view_file)
    assert (monet / "pond-portrait" / "view.png").exists() and f.current_view() == "view.png"
    assert f.add_view(view_file) == "view_2.png" and f.current_view() == "view_2.png"


def test_broken_view_leaves_no_folder(monet, tmp_path):
    (tmp_path / "broken.png").write_text("no picture")
    with pytest.raises(MonetError):
        ImageFolder.create(monet, "pond", view=tmp_path / "broken.png")
    assert list(monet.iterdir()) == []


def test_numbers_only_go_up(folder):
    assert folder.reserve("make") == "v1" and folder.reserve("make") == "v2"
    assert folder.reserve("edit", parent="v1") == "v3"


def test_number_of_a_picture_without_recipe_is_not_used_again(folder):
    draw_house().save(folder.path / "pond_v6.png")
    assert folder.reserve("make") == "v7"


def test_numbers_continue_after_old_project(monet):
    assert ImageFolder.create(monet, "rain", start_after=10).reserve("make") == "v11"


def test_ids_for_upscale_and_layers(folder):
    folder.reserve("make")
    assert folder.reserve("upscale", parent="v1", size="4K") == "v1_4k"
    assert folder.reserve("upscale", parent="v1", size="4K") == "v1_4k_2"
    assert folder.reserve("layers", parent="v1") == "layers_v1"
    assert folder.reserve("layers", parent="v1") == "layers_v1_2"
    assert folder.reserve("make") == "v2"


def test_files_for_ids(folder):
    assert folder.file("v3").name == "pond_v3.png"
    assert folder.file("v2_4k").name == "pond_v2_4k.png"
    assert folder.file("layers_v2") == folder.path / "layers_v2"


def test_ten_processes_get_ten_numbers(folder):
    code = ("import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]);"
            "from monetlib.store import ImageFolder; f = ImageFolder(Path(sys.argv[2]), 'pond'); i = f.reserve('make');"
            "f.save_recipe(i, {'operation': 'make', 'state': 'done'}); f.write_history(); print(i)")
    runs = [subprocess.Popen([sys.executable, "-c", code, str(SCRIPTS), str(folder.path.parent)], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True) for _ in range(10)]
    out = [r.communicate() for r in runs]
    assert all(r.returncode == 0 for r in runs), [e for _, e in out]
    assert sorted((o.strip() for o, _ in out), key=lambda i: int(i[1:])) == [f"v{n}" for n in range(1, 11)]
    assert folder.brief_file.read_text("utf-8").count("- **v") == 10


def test_history_is_written_below_the_brief(folder):
    folder.set_brief("Task: A calm evening.")
    done(folder)
    done(folder, "edit", parent="v1", note="without the bench")
    folder.set_status("v1", "favourite")
    folder.set_status("v2", "rejected", "the space got shorter")
    t = folder.brief_file.read_text("utf-8")
    assert "- **v2:** v1, without the bench. Rejected: the space got shorter" in t
    assert "- **v1:** from the view. Favourite" in t
    assert t.index("**v2:**") < t.index("**v1:**")
    assert folder.brief() == "Task: A calm evening."


def test_running_and_failed_versions_are_not_in_the_history(folder):
    folder.reserve("make")
    folder.save_recipe(folder.reserve("make"), {"operation": "make", "state": "failed"})
    folder.write_history()
    assert "- **v" not in folder.brief_file.read_text("utf-8")


@pytest.mark.parametrize("damage", ["marker deleted", "windows line endings"])
def test_brief_survives_hand_edits(folder, damage):
    folder.set_brief("Task: A calm evening.\n\nWatch:\n- The path is empty.")
    done(folder)
    folder.write_history()
    raw = folder.brief_file.read_bytes()
    if damage == "marker deleted":
        raw = b"\n".join(l for l in raw.split(b"\n") if not l.startswith(b"<!--"))
    else:
        raw = raw.replace(b"\n", b"\r\n")
    folder.brief_file.write_bytes(raw)
    folder.write_history()
    folder.write_history()
    t = folder.brief_file.read_text("utf-8")
    assert folder.brief() == "Task: A calm evening.\n\nWatch:\n- The path is empty."
    assert t.count("Task:") == 1 and t.count("## History") == 1 and t.count("**v1:**") == 1


def test_set_brief_keeps_the_history(folder):
    done(folder)
    folder.write_history()
    folder.set_brief("Task: New.")
    assert "**v1:**" in folder.brief_file.read_text("utf-8") and folder.brief() == "Task: New."


def test_sent_files_are_stored_once(folder):
    name = folder.keep_sent(b"abc")
    assert folder.keep_sent(b"abc") == name and folder.sent(name) == b"abc"
    assert len(list((folder.work / "sent").iterdir())) == 1


def test_unknown_version_lists_the_known_ones(folder):
    done(folder)
    with pytest.raises(MonetError, match="v1"):
        folder.recipe("v9")


def test_list_ignores_other_folders(folder, monet):
    for name in ("results", "_shared", "notes"):
        (monet / name).mkdir()
    assert [f.name for f in list_images(monet)] == ["pond"]


def test_file_that_is_blocked_for_a_moment_is_read_anyway(folder, monkeypatch):
    """Windows refuses to open a file while another run replaces it."""
    from pathlib import Path
    done(folder)
    real, blocked = Path.read_text, []

    def read_text(self, *a, **k):
        if self.suffix == ".json" and blocked.count(self.name) < 2:
            blocked.append(self.name)
            raise PermissionError(13, "in use")
        return real(self, *a, **k)
    monkeypatch.setattr(Path, "read_text", read_text)
    assert folder.recipe("v1")["state"] == "done" and len(folder.recipes()) == 1 and folder.info()["name"] == "pond"
    assert folder.reserve("make") == "v2"


def test_own_history_heading_in_the_brief_is_kept(folder):
    text = "Task: A calm evening.\n\n## History\nThe mill was built in 1890.\n\nWatch:\n- The path is empty."
    done(folder)
    folder.set_brief(text)
    folder.write_history()
    folder.write_history()
    assert folder.brief() == text and "1890" in folder.brief_file.read_text("utf-8")


def test_text_below_the_history_is_moved_into_the_brief(folder):
    folder.set_brief("Task: A calm evening.")
    done(folder)
    folder.write_history()
    with open(folder.brief_file, "a", encoding="utf-8") as f:
        f.write("\nPlease add fog.\n")
    folder.write_history()
    t = folder.brief_file.read_text("utf-8")
    assert folder.brief() == "Task: A calm evening.\n\nPlease add fog." and t.index("fog") < t.index("## History")


def test_history_without_marker_and_heading_is_not_sent(folder):
    folder.set_brief("Task: A calm evening.")
    done(folder)
    folder.write_history()
    raw = [l for l in folder.brief_file.read_text("utf-8").splitlines() if not l.startswith(("<!--", "## "))]
    folder.brief_file.write_text("\n".join(raw), "utf-8")
    assert folder.brief() == "Task: A calm evening."
    folder.write_history()
    assert folder.brief_file.read_text("utf-8").count("**v1:**") == 1


def test_note_with_several_lines_stays_one_line(folder):
    done(folder, note="warmer\nand\n\nhazy")
    folder.set_status("v1", "rejected", "too\ndark")
    folder.write_history()
    assert "from the view, warmer and hazy. Rejected: too dark\n" in folder.brief_file.read_text("utf-8")
    assert folder.brief() == ""


@pytest.mark.parametrize("encoding", ["cp1252", "utf-16", "utf-8-sig"])
def test_brief_in_other_encodings(folder, encoding):
    folder.brief_file.write_bytes("Task: Trüber Abend über dem Fluß.".encode(encoding))
    assert folder.brief() == "Task: Trüber Abend über dem Fluß."
