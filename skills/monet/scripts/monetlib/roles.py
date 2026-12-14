"""The sentence that tells the model what each picture is for. The wording was tested, so change it with care."""
from .api import Input
from .errors import MonetError
from .settings import MAX_INPUTS

LIMITS = {"view": 1, "sketch": 1, "style": 1, "closeup": 5, "mood": 2, "material": 4, "object": 4}      # in sending order

VIEW = ("Image 1 is the base drawing. Reproduce its geometry, outlines, openings and every drawn line exactly: the result must lie "
        "over image 1 line for line. Do not invent, remove or rearrange any lines.")
PAINTED = "Image 1 is the design. Layout and proportions follow image 1; edges may be broken by the brush."
FINISHED = ("Image 1 is the finished picture. Its content, geometry, framing and people stay as they are. Only what the task names "
            "changes.")
SENTENCES = {
    "sketch": "Image {n} is a copy of image 1 with marks. They show what goes where, and how big. The marks, lines and labels "
              "themselves do not appear.",
    "style": "Image {n} shows the style. Take only the way it is drawn, painted or photographed, nothing of what it shows.",
    "mood": "Image {n} shows the mood. Take only its light, sky colour and atmosphere. Nothing that stands in it appears in the "
            "picture.",
    "material": "Image {n} shows the material for {label}. Take only its colour, surface and joints. Nothing else from it appears.",
    "object": "Image {n} shows the shape of {label}. Take only this object, scaled and lit to fit the picture. Nothing else from it "
              "appears.",
}


def _check(inputs: list[Input]) -> None:
    roles = [i.role for i in inputs]
    for role, limit in LIMITS.items():
        if roles.count(role) > limit:
            raise MonetError(f"At most {limit} picture(s) can be used as {role}, not {roles.count(role)}.")
    if len(inputs) > MAX_INPUTS:
        raise MonetError(f"The model takes at most {MAX_INPUTS} pictures at once, not {len(inputs)}.")
    if "sketch" in roles and "view" not in roles:
        raise MonetError("A sketch needs a view that it was drawn on.")
    if "closeup" in roles and "style" not in roles:
        raise MonetError("Close-ups belong to a style picture.")


def build_edit(inputs: list[Input], text: str) -> str:
    """The text for an edit. Image 1 is the picture and image 2 the mask, which Google knows from their marks."""
    _check(inputs)
    if any(i.role in ("style", "closeup", "mood") for i in inputs):
        raise MonetError("An edit can use pictures of materials and objects only.")
    lines = [SENTENCES[i.role].format(n=n, label=i.label) for n, i in enumerate(inputs, 3)]
    return "\n".join(lines) + "\n\n" + text if lines else text


def build(inputs: list[Input], brief: str, painted: bool, finished: bool) -> tuple[list[Input], str]:
    """Pictures in sending order, and the whole text: one sentence per picture, then the brief."""
    _check(inputs)
    order = list(LIMITS)
    sent = sorted(inputs, key=lambda i: order.index(i.role))
    lines, closeups, style = [], [], 0
    for n, i in enumerate(sent, 1):
        if i.role == "view":
            lines.append(FINISHED if finished else PAINTED if painted else VIEW)
        elif i.role == "closeup":
            closeups.append((n, i.label))
            if len(closeups) == sum(x.role == "closeup" for x in sent):
                names = ", ".join(f"{k} {label}" for k, label in closeups)
                which = f"Images {closeups[0][0]} to {n} are close-ups" if len(closeups) > 1 else f"Image {n} is a close-up"
                lines.append(f"{which} of image {style} at full size and show{'' if len(closeups) > 1 else 's'} the marks: {names}.")
        else:
            style = n if i.role == "style" else style
            lines.append(SENTENCES[i.role].format(n=n, label=i.label))
    return sent, "\n".join(lines) + "\n\n" + brief if lines else brief
