import pytest

from monetlib.errors import NeedsYes
from monetlib.money import actual, estimate, guard


def test_estimates_are_not_below_the_paid_tests():
    assert estimate("make", "2K", 2, calls=2) == pytest.approx(0.14, abs=0.01)
    assert estimate("edit", "2K", 1) == pytest.approx(0.07, abs=0.015)
    assert estimate("layers", "2K", 6) == pytest.approx(0.385, abs=0.005)      # two runs: 33.5 and 38.2 cents
    assert estimate("upscale", "4K", 1) == pytest.approx(0.115, abs=0.005)


def test_up_to_four_images_run_without_asking():
    guard("2K", 4, 0.28, None)


@pytest.mark.parametrize("size, n", [("2K", 5), ("4K", 1), ("8K", 1)])
def test_more_or_larger_needs_a_yes(size, n):
    with pytest.raises(NeedsYes, match="40 cents") as e:
        guard(size, n, 0.40, None)
    assert e.value.details == {"estimate": 0.40}
    with pytest.raises(NeedsYes):
        guard(size, n, 0.40, 0.30)
    guard(size, n, 0.40, 0.40)


def test_approval_of_the_rounded_amount_is_enough():
    guard("4K", 1, 0.1154, 0.12)
    guard("4K", 1, 0.1154, 0.115)


def test_actual_cost():
    usage = {"total_input_tokens": 2000, "total_thought_tokens": 1000,
             "output_tokens_by_modality": [{"modality": "image", "tokens": 1680}, {"modality": "text", "tokens": 50}]}
    assert actual(usage, "2K", 1) == pytest.approx(0.003 + 0.0075 + 0.0504)
    assert actual({"total_input_tokens": 2000, "total_thought_tokens": None}, "4K", 1) == pytest.approx(0.003 + 0.1134)
