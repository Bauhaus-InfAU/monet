import pytest

from monetlib.api import Input
from monetlib.errors import MonetError
from monetlib.roles import build


def some(*roles):
    return [Input(r.split(":")[0], b"x", r.partition(":")[2]) for r in roles]


def test_order_and_numbers():
    sent, text = build(some("material:the facade", "view", "mood", "style", "closeup:leaves", "closeup:sky"), "Task: x", True, False)
    assert [i.role for i in sent] == ["view", "style", "closeup", "closeup", "mood", "material"]
    assert "Images 3 to 4 are close-ups of image 2 at full size and show the marks: 3 leaves, 4 sky." in text
    assert "Image 5 shows the mood." in text and "Image 6 shows the material for the facade." in text
    assert text.endswith("\n\nTask: x")


@pytest.mark.parametrize("painted, finished, start", [
    (False, False, "Image 1 is the base drawing. Reproduce its geometry"),
    (True, False, "Image 1 is the design. Layout and proportions follow image 1"),
    (False, True, "Image 1 is the finished picture. Its content"),
    (True, True, "Image 1 is the finished picture. Its content")])
def test_sentence_for_the_view(painted, finished, start):
    assert build(some("view"), "Task: x", painted, finished)[1].startswith(start)


def test_sketch_comes_second():
    sent, text = build(some("object:the trolley", "sketch", "view"), "Task: x", False, False)
    assert [i.role for i in sent] == ["view", "sketch", "object"]
    assert "Image 2 is a copy of image 1 with marks." in text and "Image 3 shows the shape of the trolley." in text


@pytest.mark.parametrize("roles", [["view", "mood", "mood", "mood"], ["view", "view"], ["sketch"], ["view", "closeup:sky"],
                                   ["view", "style", *["closeup:a"] * 5, "mood", "mood", *["material:a"] * 4, "object:a", "object:b"]])
def test_limits(roles):
    with pytest.raises(MonetError):
        build(some(*roles), "Task: x", False, False)


def test_text_only():
    assert build([], "Task: x", False, False) == ([], "Task: x")
