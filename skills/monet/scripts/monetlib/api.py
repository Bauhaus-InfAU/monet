"""The only module that talks to Google."""
import base64
import time
from dataclasses import dataclass, field

from .errors import ApiFailed
from .key import hide
from .money import actual, estimate
from .settings import API_VERSION, MODEL, TIMEOUT_MS


@dataclass
class Input:
    role: str
    data: bytes
    label: str = ""
    annotation: str | None = None       # "base_image" or "mask", for edits


@dataclass
class Request:
    operation: str
    inputs: list[Input]
    text: str | None
    size: str
    ratio: str | None = None
    thinking: str | None = None
    transparent: bool = False


@dataclass
class Reply:
    images: list[bytes]
    text: str = ""
    usage: dict = field(default_factory=dict)
    cost: float = 0
    seconds: float = 0


def arguments(req: Request) -> dict:
    """The call exactly as Google's documentation describes it for each operation."""
    content = []
    for i in req.inputs:
        part = {"type": "image", "mime_type": "image/png", "data": base64.b64encode(i.data).decode()}
        if i.annotation:
            part["annotations"] = [{"type": "image_metadata", "reference_type": i.annotation}]
        content.append(part)
    if req.text:
        content.append({"type": "text", "text": req.text})
    shape = {"type": "image", "mime_type": "image/png", "image_size": req.size}
    if req.ratio:
        shape["aspect_ratio"] = req.ratio
    if req.transparent:
        shape["background"] = "transparent"
    call = {"model": MODEL, "store": False, "input": content, "response_format": shape}
    if req.operation == "upscale":
        call["generation_config"] = {"image_config": {"task": "upscale"}}
    elif req.thinking:
        call["generation_config"] = {"thinking_level": req.thinking}
    if req.operation == "edit":
        call["response_modalities"] = ["text", "image"]
    return call


def client(key: str):
    from google import genai
    from google.genai import types
    # Google's library repeats failed calls by itself unless told otherwise. Each repeat could cost money.
    return genai.Client(api_key=key, http_options=types.HttpOptions(
        api_version=API_VERSION, timeout=TIMEOUT_MS, retry_options=types.HttpRetryOptions(attempts=1)))


def _explain(e: Exception) -> str:
    code = getattr(e, "status_code", None) or getattr(e, "code", None)
    said = hide(str(e))[:300]
    if code == 404:
        return f'Google does not know the model "{MODEL}". It is set in settings.py. Google says: {said}'
    if code in (401, 403) or "api key" in said.lower():
        return f"Google did not accept the API key. Google says: {said}"
    if code == 429:
        return f"The limit of this API key is used up for now. Google says: {said}"
    if code is None:
        return f"There was no connection to Google, or it broke off. The call was not repeated. If it broke off, it may have been charged. ({type(e).__name__}: {said})"
    return f"Google could not make the image. The call was not repeated. Google says: {said}"


def send(client, req: Request) -> Reply:
    start = time.monotonic()
    try:
        r = client.interactions.create(**arguments(req))
    except Exception as e:
        raise ApiFailed(_explain(e)) from e
    parts = [p for s in r.steps or [] if s.type == "model_output" for p in s.content or []]
    images = [p.data if isinstance(p.data, bytes) else base64.b64decode(p.data) for p in parts if p.type == "image" and p.data]
    text = " ".join(p.text for p in parts if p.type == "text" and p.text)
    usage, cost = {}, estimate(req.operation, req.size, len(images)) if images else 0
    try:                                    # never lose a paid picture over its price
        usage = r.usage.model_dump(mode="json") if r.usage else {}
        cost = actual(usage, req.size, len(images))
    except Exception:
        pass
    if not images:
        raise ApiFailed("Google answered without an image" + (f': "{text[:300]}"' if text else ". No reason was given."))
    return Reply(images, text, usage, cost, round(time.monotonic() - start, 1))
