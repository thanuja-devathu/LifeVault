"""FAISS vector store: exact inner-product search over L2-normalised vectors.

FAISS holds only vectors and integer IDs. Identity (vector ID <-> chunk UUID) lives in SQLite,
which is the source of truth; this index is always rebuildable.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import faiss
import numpy as np

from app.core.logging import get_logger

log = get_logger("vector_store")

INDEX_FACTORIES: dict[str, Callable[[int], faiss.Index]] = {"IndexFlatIP": faiss.IndexFlatIP}
INDEX_FILE = "vectors.faiss"
MANIFEST_FILE = "manifest.json"


@dataclass(frozen=True)
class VectorHit:
    """A nearest-neighbour result: FAISS ``vector_id`` and its inner-product (cosine) score."""

    vector_id: int
    score: float


class VectorStore:
    """Thread-safe, file-backed FAISS index of ID-mapped vectors.

    ``vector_id`` values map to ``DocumentChunk.vector_id`` in SQLite. The index is persisted
    atomically with a checksum manifest; if it is missing or unreadable it must be rebuilt.
    """

    def __init__(self, directory: Path, index_type: str = "IndexFlatIP") -> None:
        if index_type not in INDEX_FACTORIES:
            raise ValueError(f"Unsupported FAISS index type: {index_type}")
        self.index_type = index_type
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._index: faiss.Index | None = None
        self._dimension: int | None = None

    @property
    def index_path(self) -> Path:
        return self.directory / INDEX_FILE

    @property
    def manifest_path(self) -> Path:
        return self.directory / MANIFEST_FILE

    @property
    def dimension(self) -> int | None:
        return self._dimension

    @property
    def count(self) -> int:
        with self._lock:
            return int(self._index.ntotal) if self._index is not None else 0

    def load(self) -> bool:
        """Load the persisted index if present and readable. Returns True when loaded."""
        with self._lock:
            if not self.index_path.exists():
                self._index = None
                self._dimension = None
                return False
            try:
                index = faiss.read_index(str(self.index_path))
            except (RuntimeError, OSError):
                log.exception("FAISS index unreadable; it will be rebuilt from SQLite")
                self._index = None
                self._dimension = None
                return False
            self._index = index
            self._dimension = int(index.d)
            return True

    def reset(self, dimension: int) -> None:
        """Replace the index with an empty one of the given vector dimension."""
        with self._lock:
            self._index = faiss.IndexIDMap2(INDEX_FACTORIES[self.index_type](dimension))
            self._dimension = dimension

    def _require(self, dimension: int) -> faiss.Index:
        if self._index is None or self._dimension != dimension:
            self.reset(dimension)
        assert self._index is not None
        return self._index

    def ids(self) -> set[int]:
        """Return every vector ID currently in the index."""
        with self._lock:
            if self._index is None or self._index.ntotal == 0:
                return set()
            index = faiss.downcast_index(self._index)
            if not isinstance(index, faiss.IndexIDMap2):
                raise TypeError("Vector index is not an ID-mapped index")
            return {int(i) for i in faiss.vector_to_array(index.id_map)}

    def add(self, vector_ids: list[int], vectors: np.ndarray) -> None:
        """Add one row of ``vectors`` per ID; an index of a different dimension is reset first."""
        if len(vector_ids) == 0:
            return
        matrix = np.ascontiguousarray(vectors, dtype="float32")
        with self._lock:
            index = self._require(matrix.shape[1])
            index.add_with_ids(matrix, np.asarray(vector_ids, dtype="int64"))

    def remove(self, vector_ids: list[int]) -> int:
        """Remove the given IDs and return how many were actually present."""
        if not vector_ids:
            return 0
        with self._lock:
            if self._index is None:
                return 0
            return int(
                self._index.remove_ids(faiss.IDSelectorBatch(np.asarray(vector_ids, dtype="int64")))
            )

    def search(
        self, query: np.ndarray, top_k: int, allowed: set[int] | None = None
    ) -> list[VectorHit]:
        """Return up to ``k`` hits, best first; ``allowed`` restricts results to those vector IDs."""
        with self._lock:
            if self._index is None or self._index.ntotal == 0 or top_k <= 0:
                return []
            query_matrix = np.ascontiguousarray(query.reshape(1, -1), dtype="float32")
            if query_matrix.shape[1] != self._dimension:
                raise ValueError("Query dimension does not match the index dimension")
            if allowed is not None:
                if not allowed:
                    return []
                params = faiss.SearchParameters()
                params.sel = faiss.IDSelectorBatch(np.asarray(sorted(allowed), dtype="int64"))
                scores, ids = self._index.search(
                    query_matrix, min(top_k, self.count), params=params
                )
            else:
                scores, ids = self._index.search(query_matrix, min(top_k, self.count))
        return [
            VectorHit(int(i), float(score))
            for i, score in zip(ids[0], scores[0], strict=True)
            if i != -1
        ]

    def save(self, manifest: dict[str, object] | None = None) -> str | None:
        """Atomically persist the index (and manifest). Returns the index checksum."""
        with self._lock:
            if self._index is None:
                return None
            temporary_path = self.directory / f"{INDEX_FILE}.tmp"
            faiss.write_index(self._index, str(temporary_path))
            checksum = _sha256(temporary_path)
            os.replace(temporary_path, self.index_path)
            payload = dict(manifest or {})
            payload.update(
                {
                    "checksum": checksum,
                    "ntotal": int(self._index.ntotal),
                    "dimension": self._dimension,
                }
            )
            manifest_tmp = self.directory / f"{MANIFEST_FILE}.tmp"
            manifest_tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            os.replace(manifest_tmp, self.manifest_path)
            return checksum

    def delete_files(self) -> None:
        with self._lock:
            self.index_path.unlink(missing_ok=True)
            self.manifest_path.unlink(missing_ok=True)
            self._index = None
            self._dimension = None

    def size_bytes(self) -> int:
        total = 0
        for index_file in (self.index_path, self.manifest_path):
            if index_file.exists():
                total += index_file.stat().st_size
        return total


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()
