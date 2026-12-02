"""Owns the FAISS vector index lifecycle and its consistency with SQLite (source of truth)."""

from __future__ import annotations

import threading
import time

import numpy as np
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.logging import get_logger
from app.database.base import utcnow
from app.database.models import DocumentChunk, IndexMetadata
from app.database.session import FTS_TABLE
from app.ingestion.embeddings.hf_embedder import EmbedderInfo
from app.retrieval.consistency import ConsistencyChecker, ConsistencyReport
from app.storage.vector_store import VectorHit, VectorStore

log = get_logger("index")

# The FAISS file is rewritten at most this often. Embeddings are also stored in SQLite, so a crash
# before the next write is repaired at startup (see retrieval.consistency).
PERSIST_MIN_INTERVAL_SECONDS = 2.0


class IndexService:
    """Thread-safe owner of the FAISS index and its ``IndexMetadata`` row.

    SQLite is the source of truth and FAISS a rebuildable derived index. Changes are written
    to disk at most once per ``PERSIST_MIN_INTERVAL_SECONDS`` (a trailing flush covers the rest);
    call ``flush`` on shutdown.
    """

    def __init__(self, session_factory: sessionmaker[Session], store: VectorStore) -> None:
        self._sessions = session_factory
        self.store = store
        self._checker = ConsistencyChecker(session_factory, store)
        self._lock = threading.RLock()
        self._dirty = False
        self._last_persist = 0.0
        self._flush_timer: threading.Timer | None = None

    # ---- metadata -------------------------------------------------------------------------
    def metadata(self) -> IndexMetadata:
        with self._sessions() as session:
            row = session.get(IndexMetadata, 1)
            if row is None:
                row = IndexMetadata(id=1)
                session.add(row)
                session.commit()
            return row

    def version_label(self) -> str | None:
        """Return ``v<N>`` for the current index version, or None while no model is bound."""
        meta = self.metadata()
        return f"v{meta.version}" if meta.embedding_model_id else None

    def bind_model(self, embedder_info: EmbedderInfo) -> None:
        """Record the embedding model for this index; refuse silently mixing models."""
        with self._lock, self._sessions() as session:
            row = session.get(IndexMetadata, 1) or IndexMetadata(id=1)
            session.add(row)
            if row.embedding_model_id and row.embedding_model_id != embedder_info.model_id:
                raise ValueError("Index was built with a different embedding model")
            row.embedding_model_id = embedder_info.model_id
            row.embedding_revision = embedder_info.revision
            row.dimension = embedder_info.dimension
            row.index_type = self.store.index_type
            row.normalized = embedder_info.normalized
            row.library_version = embedder_info.library_version
            session.commit()

    def is_bound_to(self, model_id: str) -> bool:
        """True if the index is unbound or was built with ``model_id`` (vectors are compatible)."""
        meta = self.metadata()
        return meta.embedding_model_id in (None, model_id)

    def begin_rebuild(self, model_id: str) -> None:
        """Start a new index version for ``model_id``: clears all vectors, keeps SQLite text."""
        with self._lock, self._sessions() as session:
            row = session.get(IndexMetadata, 1) or IndexMetadata(id=1)
            session.add(row)
            row.version = (row.version or 0) + 1
            row.embedding_model_id = None
            row.dimension = None
            row.chunk_count = 0
            row.checksum = None
            session.execute(update(DocumentChunk).values(vector_id=None, embedding=None))
            session.commit()
        self.store.delete_files()
        self._dirty = False
        log.info("Started new index version for model %s", model_id)

    def allocate_vector_ids(self, count: int) -> list[int]:
        """Reserve ``count`` consecutive FAISS vector IDs; IDs are never reused."""
        with self._lock, self._sessions() as session:
            row = session.get(IndexMetadata, 1)
            if row is None:
                row = IndexMetadata(id=1)
                session.add(row)
                session.flush()
            start = row.next_vector_id
            row.next_vector_id = start + count
            session.commit()
        return list(range(start, start + count))

    # ---- vector operations -------------------------------------------------------------------
    def add_vectors(self, vector_ids: list[int], vectors: np.ndarray) -> None:
        with self._lock:
            self.store.add(vector_ids, vectors)
            self._mark_changed()

    def remove_vectors(self, vector_ids: list[int]) -> None:
        ids = [vector_id for vector_id in vector_ids if vector_id is not None]
        if not ids:
            return
        with self._lock:
            self.store.remove(ids)
            self._mark_changed()

    def search(
        self, query_vector: np.ndarray, top_k: int, allowed: set[int] | None
    ) -> list[VectorHit]:
        return self.store.search(query_vector, top_k, allowed)

    def _mark_changed(self) -> None:
        """Persist now if the last write is old enough, else schedule a trailing write."""
        self._dirty = True
        since_last = time.monotonic() - self._last_persist
        if since_last >= PERSIST_MIN_INTERVAL_SECONDS:
            self._persist()
        elif self._flush_timer is None:
            self._flush_timer = threading.Timer(
                PERSIST_MIN_INTERVAL_SECONDS - since_last, self.flush
            )
            self._flush_timer.daemon = True
            self._flush_timer.start()

    def flush(self) -> None:
        """Write any pending index changes to disk (also called on shutdown)."""
        with self._lock:
            self._flush_timer = None
            if self._dirty:
                self._persist()

    def _persist(self) -> None:
        self._dirty = False
        self._last_persist = time.monotonic()
        meta = self.metadata()
        checksum = self.store.save(
            {
                "version": meta.version,
                "embedding_model_id": meta.embedding_model_id,
                "embedding_revision": meta.embedding_revision,
                "index_type": meta.index_type,
                "normalized": meta.normalized,
                "library_version": meta.library_version,
            }
        )
        with self._sessions() as session:
            row = session.get(IndexMetadata, 1)
            if row is not None:
                row.chunk_count = self.store.count
                row.checksum = checksum
                row.updated_at = utcnow()
                session.commit()

    # ---- consistency -------------------------------------------------------------------------
    def check(self, repair: bool = False) -> ConsistencyReport:
        """Compare chunks, FTS rows, vector IDs and FAISS contents; optionally repair."""
        with self._lock:
            meta = self.metadata()
            if self.store.dimension is None:
                self.store.load()
            report, faiss_changed = self._checker.check(meta.embedding_model_id, repair)
            if faiss_changed:
                self._persist()
            return report

    def purge_document_vectors(self, session: Session, document_id: str) -> list[int]:
        """Return the document's vector IDs so the caller can remove them from FAISS."""
        ids = [
            row[0]
            for row in session.execute(
                select(DocumentChunk.vector_id).where(
                    DocumentChunk.document_id == document_id, DocumentChunk.vector_id.is_not(None)
                )
            )
            if row[0] is not None
        ]
        return ids

    def purge_fts(self, session: Session, document_id: str) -> None:
        session.execute(text(f"DELETE FROM {FTS_TABLE} WHERE document_id = :d"), {"d": document_id})
