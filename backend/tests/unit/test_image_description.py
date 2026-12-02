from __future__ import annotations

from unittest.mock import Mock

import httpx
import pytest
from PIL import Image

from app.core.config import Settings
from app.ingestion.image_description import ImageDescriber, ImageDescriptionUnavailable


def _response(content: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={"message": {"content": content}},
        request=httpx.Request("POST", "http://127.0.0.1:11434/api/chat"),
    )


def test_retries_an_empty_vision_response(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(ollama_vision_model="qwen3-vl:32b")
    image = Image.new("RGB", (20, 20), "orange")
    post = Mock(side_effect=[_response("  "), _response("A sunset over the sea.")])
    monkeypatch.setattr(ImageDescriber, "_require_local_vision_model", staticmethod(Mock()))
    monkeypatch.setattr("app.ingestion.image_description.httpx.post", post)

    description = ImageDescriber(settings).describe(image)

    assert description == "A sunset over the sea."
    assert post.call_count == 2
    assert post.call_args.kwargs["json"]["options"]["num_predict"] == 512


def test_fails_after_two_empty_vision_responses(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(ollama_vision_model="qwen3-vl:32b")
    image = Image.new("RGB", (20, 20), "orange")
    post = Mock(side_effect=[_response(" "), _response("")])
    monkeypatch.setattr(ImageDescriber, "_require_local_vision_model", staticmethod(Mock()))
    monkeypatch.setattr("app.ingestion.image_description.httpx.post", post)

    with pytest.raises(ImageDescriptionUnavailable, match="returned no description"):
        ImageDescriber(settings).describe(image)

    assert post.call_count == 2
