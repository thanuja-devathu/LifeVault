"""Local Hugging Face embedding adapter (sentence-transformers).

Models are loaded from the local cache only. Downloads happen via ``scripts/download_models.py``;
a normal request never triggers a silent download.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

import numpy as np

from app.core.errors import SearchNotReady
from app.core.logging import get_logger

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

log = get_logger("embeddings")

QUERY_PREFIXES: list[tuple[str, str, str]] = [
    # (model id fragment, query prefix, document prefix) - follow each model card exactly.
    ("e5", "query: ", "passage: "),
    ("bge-", "Represent this sentence for searching relevant passages: ", ""),
]
MAX_SEQ_LENGTH = 512
DEFAULT_SEQ_LENGTH = 256


class Embedder(Protocol):
    """Contract for a local text-embedding model.

    Vectors are float32 and L2-normalised, so inner product equals cosine similarity. Methods may
    raise ``SearchNotReady`` if the model is unavailable. Instances are used from several threads.
    """

    model_id: str

    @property
    def dimension(self) -> int: ...

    def warm_up(self) -> None: ...

    def encode_documents(self, texts: list[str], batch_size: int = 32) -> np.ndarray: ...

    def encode_query(self, text: str) -> np.ndarray: ...

    def info(self) -> EmbedderInfo: ...


@dataclass(frozen=True)
class EmbedderInfo:
    """Identity of an embedding model, recorded with the index to detect model changes."""

    model_id: str
    revision: str | None
    dimension: int
    normalized: bool
    library_version: str


def prefixes_for(model_id: str) -> tuple[str, str]:
    """Return the ``(query_prefix, document_prefix)`` the model card requires, or empty strings."""
    lowered = model_id.lower()
    for fragment, query_prefix, doc_prefix in QUERY_PREFIXES:
        if fragment in lowered:
            return query_prefix, doc_prefix
    return "", ""


def _cached_file(model_id: str, filename: str) -> str | None:
    from huggingface_hub import try_to_load_from_cache

    found = try_to_load_from_cache(model_id, filename)
    return found if isinstance(found, str) else None


def model_cached(model_id: str) -> bool:
    """True when config and weights are in the local cache (never touches the network)."""
    try:
        if _cached_file(model_id, "config.json") is None:
            return False
        return any(
            _cached_file(model_id, name) for name in ("model.safetensors", "pytorch_model.bin")
        )
    except (OSError, ValueError):
        log.warning("Could not inspect the model cache for %s", model_id, exc_info=True)
        return False


def resolve_revision(model_id: str) -> str | None:
    """Return the cached snapshot revision (commit hash) of a model, or None if not cached."""
    config = _cached_file(model_id, "config.json")
    return config.rstrip("/").split("/")[-2] if config else None


def _usable_seq_length(model: SentenceTransformer) -> int:
    """Raise the model's sequence limit up to the architecture's position limit (max 512)."""
    current = int(model.max_seq_length or DEFAULT_SEQ_LENGTH)
    config = getattr(getattr(model[0], "auto_model", None), "config", None)
    positions = getattr(config, "max_position_embeddings", None)
    if not isinstance(positions, int):
        return current
    return max(current, min(MAX_SEQ_LENGTH, positions - 2))


class HuggingFaceEmbedder:
    """Sentence-transformers embedder that lazily loads the model from the local cache on CPU.

    Applies the model's query/document prefixes and returns normalised float32 vectors. Loading is
    guarded by a lock; a missing local model raises ``SearchNotReady`` instead of downloading.
    """

    def __init__(self, model_id: str, revision: str = "main", torch_threads: int = 8) -> None:
        self.model_id = model_id
        self.revision = revision
        self._model: SentenceTransformer | None = None
        self._lock = threading.Lock()
        self._threads = torch_threads
        self._query_prefix, self._doc_prefix = prefixes_for(model_id)

    def _load(self) -> SentenceTransformer:
        with self._lock:
            if self._model is not None:
                return self._model
            if not model_cached(self.model_id):
                raise SearchNotReady(
                    f"Embedding model '{self.model_id}' is not available locally. "
                    f"Run: python scripts/download_models.py {self.model_id}"
                )
            import torch
            from sentence_transformers import SentenceTransformer

            torch.set_num_threads(self._threads)
            log.info("Loading embedding model %s", self.model_id)
            try:
                model = SentenceTransformer(self.model_id, local_files_only=True, device="cpu")
            except Exception as error:  # torch/transformers raise many types for a broken cache
                log.error("Failed to load embedding model %s", self.model_id, exc_info=True)
                raise SearchNotReady(
                    f"Embedding model '{self.model_id}' could not be loaded "
                    f"({type(error).__name__}: {error}). "
                    f"Re-download it with: python scripts/download_models.py {self.model_id}"
                ) from error
            model.max_seq_length = _usable_seq_length(model)
            self._model = model
            return model

    def warm_up(self) -> None:
        """Load the model now so the first request does not pay for it."""
        self._load()

    @property
    def dimension(self) -> int:
        model = self._load()
        # sentence-transformers renamed this accessor in v5; support both.
        getter = getattr(model, "get_embedding_dimension", None) or (
            model.get_sentence_embedding_dimension
        )
        dimension = getter()
        if dimension is None:
            raise RuntimeError(f"Model '{self.model_id}' did not report an embedding dimension")
        return int(dimension)

    def encode_documents(self, texts: list[str], batch_size: int = 32) -> np.ndarray:
        """Embed passages; returns a float32 array of shape ``(len(texts), dimension)``."""
        model = self._load()
        vectors = model.encode(
            [self._doc_prefix + text for text in texts],
            batch_size=batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype="float32")

    def encode_query(self, text: str) -> np.ndarray:
        """Embed a search query; returns a float32 vector of shape ``(dimension,)``."""
        model = self._load()
        vector = model.encode(
            [self._query_prefix + text],
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return np.asarray(vector[0], dtype="float32")

    def info(self) -> EmbedderInfo:
        import sentence_transformers

        return EmbedderInfo(
            model_id=self.model_id,
            revision=resolve_revision(self.model_id) or self.revision,
            dimension=self.dimension,
            normalized=True,
            library_version=f"sentence-transformers {sentence_transformers.__version__}",
        )


class EmbedderProvider:
    """Returns the embedder for the *currently configured* model id, caching one instance."""

    def __init__(self, revision: str, torch_threads: int) -> None:
        self._revision = revision
        self._threads = torch_threads
        self._cache: dict[str, Embedder] = {}
        self._lock = threading.Lock()

    def get(self, model_id: str) -> Embedder:
        """Return the embedder for ``model_id``, replacing the cached one if the model changed."""
        with self._lock:
            embedder = self._cache.get(model_id)
            if embedder is None:
                embedder = HuggingFaceEmbedder(model_id, self._revision, self._threads)
                self._cache = {model_id: embedder}
            return embedder

    def preload(self, model_id: str) -> None:
        """Load the model if it is already cached locally; never downloads."""
        if model_cached(model_id):
            self.get(model_id).warm_up()
