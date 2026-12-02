"""Local Ollama HTTP client (loopback by default). No content ever leaves the machine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx

from app.core.errors import LLMModelMissing, LLMTimeout, LLMUnavailable
from app.core.logging import get_logger

log = get_logger("ollama")

# Fixed so the same question over the same evidence gives the same answer.
SEED = 7


@dataclass
class OllamaHealth:
    """Result of probing Ollama: reachability and whether the configured model is installed."""

    reachable: bool
    model_installed: bool
    installed_models: list[str] = field(default_factory=list)
    error: str | None = None


def _same_model(first: str, second: str) -> bool:
    def norm(name: str) -> str:
        return name if ":" in name else f"{name}:latest"

    return norm(first) == norm(second)


class OllamaClient:
    """Synchronous client for a local Ollama server's chat API.

    Failures are mapped to ``LLMUnavailable``, ``LLMModelMissing`` or ``LLMTimeout``; ``health``
    never raises.
    """

    def __init__(
        self, base_url: str, model: str, timeout_seconds: int, context_window: int, enabled: bool
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout_seconds
        self.context_window = context_window
        self.enabled = enabled

    def health(self) -> OllamaHealth:
        if not self.enabled:
            return OllamaHealth(False, False, error="Ollama is disabled (OLLAMA_ENABLED=false)")
        try:
            response = httpx.get(f"{self.base_url}/api/tags", timeout=3.0)
            response.raise_for_status()
            names = [
                str(model_entry.get("name", ""))
                for model_entry in response.json().get("models", [])
            ]
        except (httpx.HTTPError, ValueError) as exc:
            return OllamaHealth(False, False, error=f"Ollama not reachable: {type(exc).__name__}")
        return OllamaHealth(
            True,
            any(_same_model(installed_name, self.model) for installed_name in names),
            sorted(names),
            None,
        )

    def chat(self, system: str, user: str) -> str:
        """Send one non-streaming system+user exchange and return the reply text."""
        if not self.enabled:
            raise LLMUnavailable("Ollama is disabled in the configuration (OLLAMA_ENABLED=false)")
        payload: dict[str, Any] = {
            "model": self.model,
            "stream": False,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "options": {"temperature": 0.0, "seed": SEED, "num_ctx": self.context_window},
        }
        try:
            response = httpx.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=httpx.Timeout(self.timeout, connect=5.0),
            )
        except httpx.ConnectError as exc:
            raise LLMUnavailable(
                f"Cannot reach Ollama at {self.base_url}. Start it with `ollama serve`."
            ) from exc
        except httpx.TimeoutException as exc:
            raise LLMTimeout(
                f"Ollama did not answer within {self.timeout}s (model '{self.model}')."
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMUnavailable(f"Ollama request failed: {type(exc).__name__}") from exc
        if response.status_code == 404:
            raise LLMModelMissing(
                f"Model '{self.model}' is not installed. Run: ollama pull {self.model}"
            )
        if response.status_code >= 400:
            log.warning("Ollama returned HTTP %d", response.status_code)
            raise LLMUnavailable(f"Ollama returned HTTP {response.status_code}")
        try:
            return str(response.json()["message"]["content"])
        except (KeyError, ValueError, TypeError) as exc:
            raise LLMUnavailable("Ollama returned an unexpected response") from exc
