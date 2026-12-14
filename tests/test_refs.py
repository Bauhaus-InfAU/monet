import pytest
from conftest import draw_house
from PIL import Image

from monetlib import refs
from monetlib.errors import MonetError
from monetlib.images import from_bytes, load

ALL = (0, 0, 1, 1)
THREE = [("leaves", (0, 0, .2, .2)), ("sky", (.3, 0, .4, .2)), ("ground", (0, .8, .5, .2))]


@pytest.fixture
def photo(tmp_path):
    p = tmp_path / "IMG 1234.jpg"
    draw_house((1000, 1000)).save(p)
    return p


@pytest.fixture
def folder_of(monet):
    return monet / "_shared" / "references"


def test_material_is_stored_as_its_crop(monet, photo, folder_of):
    assert refs.add(monet, photo, "Timber Façade", "material", (.1, .5, .4, .2), [], "from the site visit") == "timber-facade"
    assert load(folder_of / "timber-facade.png").size == (400, 200)
    assert load(folder_of / "_full" / "timber-facade.png").size == (1000, 1000)
    entry = refs.index(monet)["timber-facade"]
    assert entry["purpose"] == "material" and entry["note"] == "from the site visit" and entry["source"] == "IMG 1234.jpg"


@pytest.mark.parametrize("purpose", ["material", "object"])
def test_material_and_object_need_a_crop_and_a_label(monet, photo, purpose):
    with pytest.raises(MonetError, match="crop"):
        refs.add(monet, photo, "timber", purpose, None, [], "")
    assert refs.index(monet) == {}
    refs.add(monet, photo, "timber", purpose, ALL, [], "")
    with pytest.raises(MonetError, match=f"{purpose}=timber:"):
        refs.resolve(monet, f"{purpose}=timber")


def test_label_may_contain_anything(monet, photo):
    refs.add(monet, photo, "timber", "material", ALL, [], "")
    (i,) = refs.resolve(monet, "material=timber:all parapets: left = right")
    assert (i.role, i.label) == ("material", "all parapets: left = right")


def test_style_brings_its_closeups_at_full_size(monet, photo, folder_of):
    refs.add(monet, photo, "dry-brush", "style", None, THREE, "")
    inputs = refs.resolve(monet, "style=dry-brush")
    assert [(i.role, i.label) for i in inputs] == [("style", ""), ("closeup", "leaves"), ("closeup", "sky"), ("closeup", "ground")]
    assert [from_bytes(i.data).size for i in inputs] == [(1000, 1000), (200, 200), (400, 200), (500, 200)]
    assert (folder_of / "dry-brush" / "whole.png").exists() and (folder_of / "dry-brush" / "leaves.png").exists()


@pytest.mark.parametrize("closeups", [THREE[:2], [(str(n), (0, 0, .2, .2)) for n in range(6)], THREE + [("Sky", ALL)]])
def test_style_needs_three_to_five_different_closeups(monet, photo, folder_of, closeups):
    with pytest.raises(MonetError, match="close-up"):
        refs.add(monet, photo, "dry-brush", "style", None, closeups, "")
    assert refs.index(monet) == {} and not (folder_of / "dry-brush").exists()


def test_area_outside_the_picture_leaves_nothing(monet, photo, folder_of):
    with pytest.raises(MonetError, match="between 0 and 1"):
        refs.add(monet, photo, "dry-brush", "style", None, THREE[:2] + [("x", (.5, .5, .9, .1))], "")
    assert refs.index(monet) == {} and not (folder_of / "dry-brush").exists()


@pytest.mark.parametrize("name", ["_full", "???"])
def test_unusable_names(monet, photo, name):
    with pytest.raises(MonetError):
        refs.add(monet, photo, name, "mood", None, [], "")


def test_a_name_is_never_overwritten(monet, photo, folder_of):
    refs.add(monet, photo, "dusk", "mood", None, [], "")
    before = (folder_of / "dusk.png").read_bytes()
    with pytest.raises(MonetError, match="already"):
        refs.add(monet, photo, "Dusk", "material", ALL, [], "")
    assert (folder_of / "dusk.png").read_bytes() == before


def test_unknown_name_lists_the_known_ones(monet, photo):
    refs.add(monet, photo, "dusk", "mood", None, [], "")
    with pytest.raises(MonetError, match="dusk"):
        refs.resolve(monet, "mood=dawn")


def test_a_reference_is_used_for_its_purpose_only(monet, photo):
    refs.add(monet, photo, "dusk", "mood", None, [], "")
    with pytest.raises(MonetError, match="mood"):
        refs.resolve(monet, "material=dusk:the facade")


@pytest.mark.parametrize("spec", ["dusk", "view=dusk", "=dusk", "mood="])
def test_senseless_references(monet, photo, spec):
    refs.add(monet, photo, "dusk", "mood", None, [], "")
    with pytest.raises(MonetError):
        refs.resolve(monet, spec)


def test_small_crop_is_enlarged_only_for_sending(monet, photo, folder_of, capsys):
    refs.add(monet, photo, "timber", "material", (0, 0, .1, .05), [], "")
    (i,) = refs.resolve(monet, "material=timber:the facade")
    assert from_bytes(i.data).size == (300, 150) and load(folder_of / "timber.png").size == (100, 50)
    assert "timber" in capsys.readouterr().out


def test_huge_mood_is_sent_smaller(monet, tmp_path):
    Image.new("RGB", (5000, 2500)).save(tmp_path / "huge.png")
    refs.add(monet, tmp_path / "huge.png", "dusk", "mood", None, [], "")
    assert from_bytes(refs.resolve(monet, "mood=dusk")[0].data).size == (2048, 1024)


def test_references_reach_google_and_the_recipe(pond, photo, google, monet_run):
    assert monet_run("add-ref", "--file", photo, "--name", "timber", "--purpose", "material", "--crop", "0.1,0.5,0.4,0.2")[0] == 0
    client = google()
    assert monet_run("make", "--image", "pond", "--count", 1, "--ref", "material=timber:the facade")[0] == 0
    assert {"role": "material", "label": "the facade"}.items() <= pond.recipe("v1")["inputs"][1].items()
    assert pond.recipe("v1")["refs"] == ["material=timber:the facade"]
    assert [p["type"] for p in client.last["input"]] == ["image", "image", "text"]
    assert "Image 2 shows the material for the facade." in client.last["input"][-1]["text"]


def test_nothing_is_sent_without_a_role(pond, photo, google, monet_run):
    refs.add(pond.path.parent, photo, "dusk", "mood", None, [], "")
    client = google()
    monet_run("make", "--image", "pond", "--count", 1)
    assert [i["role"] for i in pond.recipe("v1")["inputs"]] == ["view"] and len(client.last["input"]) == 2


def test_unknown_reference_costs_nothing(pond, google, monet_run):
    client = google()
    assert monet_run("make", "--image", "pond", "--ref", "mood=dawn")[0] == 2
    assert client.calls == 0 and pond.recipes() == []


def test_painted_style_loosens_the_view_by_itself(pond, photo, google, monet_run):
    shots = [x for label, box in THREE for x in ("--closeup", f"{label}={','.join(map(str, box))}")]
    assert monet_run("add-ref", "--file", photo, "--name", "dry-brush", "--purpose", "style", "--painted", *shots)[0] == 0
    client = google()
    monet_run("make", "--image", "pond", "--count", 1, "--ref", "style=dry-brush")
    assert client.last["input"][-1]["text"].startswith("Image 1 is the design.")


def test_list_of_references(monet, photo, monet_run):
    assert monet_run("refs")[1] == {"references": {}}
    refs.add(monet, photo, "dusk", "mood", None, [], "only the sky")
    assert monet_run("refs")[1]["references"]["dusk"]["note"] == "only the sky"
