"""What a run costs, and when to ask first."""
from .errors import NeedsYes
from .settings import FREE_IMAGES, IMAGE_TOKENS, PRICE_IMAGE, PRICE_IN, PRICE_THINK

# Dollars per call for reading the pictures and thinking. The highest values from the tests of December 2026,
# because nobody should pay more than they said yes to
EXTRA = {"make": 0.02, "edit": 0.02, "layers": 0.082, "enlarge": 0.002}


def estimate(operation: str, size: str, outputs: int, calls: int = 1) -> float:
    return round(outputs * IMAGE_TOKENS[size] * PRICE_IMAGE / 1e6 + calls * EXTRA[operation], 4)


def actual(usage: dict, size: str, images: int) -> float:
    by_kind = usage.get("output_tokens_by_modality")
    tokens = (sum(m["tokens"] for m in by_kind if str(m["modality"]).lower() == "image") if by_kind
              else IMAGE_TOKENS[size] * images)
    return round(((usage.get("total_input_tokens") or 0) * PRICE_IN + (usage.get("total_thought_tokens") or 0) * PRICE_THINK
                  + tokens * PRICE_IMAGE) / 1e6, 4)


def in_words(dollars: float) -> str:
    return f"{dollars * 100:.0f} cents" if dollars < 1 else f"${dollars:.2f}"


def guard(size: str, outputs: int, cost: float, approved: float | None) -> None:
    """More than 4 images at once, or any image at 4K or 8K, needs a yes to at least the estimate."""
    if size in ("1K", "2K") and outputs <= FREE_IMAGES:
        return
    if approved is None or approved < cost - 0.005:         # people say yes to rounded amounts
        error = NeedsYes(f"This costs about {in_words(cost)} and needs a yes first.")
        error.details = {"estimate": round(cost, 2)}
        raise error
