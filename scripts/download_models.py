"""Download Hugging Face models into the local cache (the only step that needs internet).

Usage:
    python scripts/download_models.py                 # configured embedding (+ reranker if enabled)
    python scripts/download_models.py <model-id> ...  # explicit model IDs
    python scripts/download_models.py --check         # exit 0 when the configured models are cached

With HF_LOCAL_FILES_ONLY=true the script only verifies the cache and never uses the network.
"""

from __future__ import annotations

import sys

from app.core.config import Settings
from app.core.logging import configure_script, get_logger
from app.ingestion.embeddings.hf_embedder import model_cached

log = get_logger("models")

# Weights in other frameworks/formats are never used by sentence-transformers on CPU.
IGNORED_FILE_PATTERNS = [
    "onnx/*",
    "openvino/*",
    "*.onnx",
    "*.msgpack",
    "*.h5",
    "*.ot",
    "tf_model*",
    "flax_model*",
    "rust_model*",
]


def configured_models(settings: Settings) -> list[str]:
    models = [settings.hf_embedding_model_id]
    if settings.hf_reranker_enabled:
        models.append(settings.hf_reranker_model_id)
    return models


def download(settings: Settings, model_id: str) -> bool:
    # Imported here, not at module level: huggingface_hub reads HF_HOME when it is first imported,
    # and get_settings() (called in main) is what points it at the project's model cache.
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import HfHubHTTPError

    log.info("Downloading %s -> %s", model_id, settings.hf_home)
    revision = (
        settings.hf_embedding_revision if model_id == settings.hf_embedding_model_id else None
    )
    try:
        path = snapshot_download(model_id, revision=revision, ignore_patterns=IGNORED_FILE_PATTERNS)
    except (OSError, ValueError, HfHubHTTPError) as exc:
        log.error("Download failed for %s: %s: %s", model_id, type(exc).__name__, exc)
        return False
    log.info("Downloaded %s to %s", model_id, path)
    return True


def main(argv: list[str]) -> int:
    settings, _ = configure_script("models")
    settings.ensure_directories()
    explicit = [arg for arg in argv if not arg.startswith("--")]
    model_ids = explicit or configured_models(settings)

    if "--check" in argv:
        return 0 if all(model_cached(model_id) for model_id in model_ids) else 1
    if settings.hf_local_files_only:
        missing = [model_id for model_id in model_ids if not model_cached(model_id)]
        for model_id in missing:
            log.error("Not cached and HF_LOCAL_FILES_ONLY=true: %s", model_id)
        return 1 if missing else 0
    return 0 if all([download(settings, model_id) for model_id in model_ids]) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
