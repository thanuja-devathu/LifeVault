"""Isolated settings for tests, benchmarks and experiments (never touches the real data directory)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT, Settings

DEFAULT_MODEL_CACHE = PROJECT_ROOT / "data" / "models" / "huggingface"
UNREACHABLE_OLLAMA_URL = "http://127.0.0.1:9"


def sandbox_settings(root: Path, **overrides: Any) -> Settings:
    """Settings whose database, uploads, index, logs and temp files all live under ``root``.

    The Hugging Face model cache is shared with the real install (models are read-only), and
    Ollama points at an unreachable port unless overridden, so no run can call a real LLM by
    accident.
    """
    values: dict[str, Any] = {
        "data_dir": root,
        "upload_dir": root / "uploads",
        "database_url": f"sqlite:///{root / 'sandbox.db'}",
        "faiss_dir": root / "index",
        "model_cache_dir": root / "models",
        "log_dir": root / "logs",
        "temp_dir": root / "tmp",
        "hf_home": DEFAULT_MODEL_CACHE,
        "app_env": "test",
        "ollama_base_url": UNREACHABLE_OLLAMA_URL,
        "ollama_model": "sandbox-model",
        "log_level": "WARNING",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)
