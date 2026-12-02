"""Optional local cross-encoder reranker (Hugging Face)."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING

from app.core.errors import SearchNotReady
from app.core.logging import get_logger
from app.ingestion.embeddings.hf_embedder import model_cached

if TYPE_CHECKING:
    from sentence_transformers import CrossEncoder

log = get_logger("reranker")


class RerankerProvider:
    """Lazily loads one cross-encoder from the local cache and scores query/passage pairs.

    Never downloads; a missing model raises ``SearchNotReady``. Loading is guarded by a lock.
    """

    def __init__(self, torch_threads: int = 8) -> None:
        self._model: CrossEncoder | None = None
        self._model_id: str | None = None
        self._lock = threading.Lock()
        self._threads = torch_threads

    def available(self, model_id: str) -> bool:
        return model_cached(model_id)

    def _load(self, model_id: str) -> CrossEncoder:
        with self._lock:
            if self._model is not None and self._model_id == model_id:
                return self._model
            if not model_cached(model_id):
                raise SearchNotReady(
                    f"Reranker model '{model_id}' is not available locally. "
                    f"Run: python scripts/download_models.py {model_id}"
                )
            import torch
            from sentence_transformers import CrossEncoder

            torch.set_num_threads(self._threads)
            log.info("Loading reranker model %s", model_id)
            self._model = CrossEncoder(model_id, device="cpu", local_files_only=True)
            self._model_id = model_id
            return self._model

    def score(self, model_id: str, query: str, passages: list[str]) -> list[float]:
        model = self._load(model_id)
        scores = model.predict([(query, passage) for passage in passages], show_progress_bar=False)
        return [float(relevance) for relevance in scores]
