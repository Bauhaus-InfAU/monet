import base64

import pytest
from conftest import FakeClient

from monetlib.api import Input, Request, arguments, send
from monetlib.errors import ApiFailed

MAKE = Request("make", [Input("view", b"x")], "Task: ...", "2K", ratio="3:4")


def test_make_arguments():
    a = arguments(MAKE)
    assert a["model"] == "gemini-nano-banana-3" and a["store"] is False
    assert a["response_format"] == {"type": "image", "mime_type": "image/png", "image_size": "2K", "aspect_ratio": "3:4"}
    assert a["input"] == [{"type": "image", "mime_type": "image/png", "data": base64.b64encode(b"x").decode()},
                          {"type": "text", "text": "Task: ..."}]
    assert "generation_config" not in a


def test_upscale_sends_only_the_picture():
    a = arguments(Request("upscale", [Input("picture", b"x")], None, "4K"))
    assert [p["type"] for p in a["input"]] == ["image"] and "aspect_ratio" not in a["response_format"]
    assert a["generation_config"] == {"image_config": {"task": "upscale"}}


def test_edit_marks_base_and_mask():
    a = arguments(Request("edit", [Input("picture", b"x", annotation="base_image"), Input("mask", b"y", annotation="mask")],
                          "The path is empty.", "2K", thinking="medium"))
    assert a["input"][0]["annotations"] == [{"type": "image_metadata", "reference_type": "base_image"}]
    assert a["input"][1]["annotations"] == [{"type": "image_metadata", "reference_type": "mask"}]
    assert a["response_modalities"] == ["text", "image"] and a["generation_config"] == {"thinking_level": "medium"}


def test_background_only_for_extracting():
    assert "background" not in arguments(Request("layers", [], "x", "2K", thinking="high"))["response_format"]
    assert arguments(Request("layers", [], "x", "2K", thinking="high", transparent=True))["response_format"]["background"] == "transparent"


def test_all_images_are_read():
    reply = send(FakeClient(images=6), MAKE)
    assert len(reply.images) == 6 and all(i.startswith(b"\x89PNG") for i in reply.images)
    assert reply.cost == pytest.approx(0.003 + 0.0075 + 6 * 0.0504) and reply.usage["total_input_tokens"] == 2000


class Refused(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.status_code = code


@pytest.mark.parametrize("client, says", [
    (FakeClient(images=0, text="I cannot draw this"), "I cannot draw this"),
    (FakeClient(error=ConnectionError("reset")), "connection"),
    (FakeClient(error=Refused(404, "models/gemini-nano-banana-3 is not found")), "settings.py"),
    (FakeClient(error=Refused(403, "API key AIzaSecretSecretSecretSecret not valid")), "key"),
    (FakeClient(error=Refused(429, "quota")), "limit"),
])
def test_failure_is_one_call_and_a_plain_message(client, says):
    with pytest.raises(ApiFailed, match=says) as e:
        send(client, MAKE)
    assert client.calls == 1 and "AIza" not in str(e.value)


def test_googles_library_does_not_retry_by_itself():
    from unittest import mock

    from google.genai import _api_client

    from monetlib.api import client
    http = __import__("httpx2" if _api_client._get_http_client_backend() == "httpx2" else "httpx")

    def busy(*a, **k):
        return http.Response(429, request=http.Request("POST", "https://example.org"),
                             headers={"retry-after-ms": "1", "content-type": "application/json"},
                             content='{"error": {"code": "too_many_requests", "message": "quota"}}')
    with mock.patch.object(http.Client, "send", side_effect=busy) as sent:
        with pytest.raises(ApiFailed, match="limit"):
            send(client("test-key"), MAKE)
    assert sent.call_count == 1
