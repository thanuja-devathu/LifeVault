"""Dependency and readiness checks for the health endpoints."""

from __future__ import annotations

import sqlite3

import faiss
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.logging import get_logger
from app.ingestion.embeddings.hf_embedder import model_cached
from app.ingestion.ocr import tesseract_available, tesseract_languages
from app.question_answering.ollama_client import OllamaClient
from app.schemas.system import ComponentStatus, DependencyHealth
from app.services.index_service import IndexService
from app.services.settings_service import SettingsService

log = get_logger("health")


def _download_hint(model_id: str) -> str:
    return f"Model not cached. Run: python scripts/download_models.py {model_id}"


class HealthService:
    """Reports each local dependency separately; Ollama never affects backend health."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        index: IndexService,
        settings: SettingsService,
        ollama: OllamaClient,
    ) -> None:
        self._sessions = session_factory
        self._index = index
        self._settings = settings
        self._ollama = ollama

    def database_ok(self) -> bool:
        try:
            with self._sessions() as session:
                session.execute(text("SELECT 1"))
        except SQLAlchemyError:
            log.error("Database health check failed", exc_info=True)
            return False
        return True

    def dependencies(self) -> DependencyHealth:
        model_id = self._settings.embedding_model_id
        embedding_cached = model_cached(model_id)
        index_bound = self._index.is_bound_to(model_id)
        components = {
            "database": self._database(),
            "fts5": self._fts(),
            "faiss": self._faiss(index_bound),
            "embedding_model": self._embedding_model(model_id, embedding_cached),
            "reranker": self._reranker(),
            "ocr": self._ocr(),
            "ollama": self._ollama_status(),
        }
        search_ready = all(
            [
                components["database"].status == "ok",
                components["fts5"].status == "ok",
                embedding_cached,
                index_bound,
            ]
        )
        qa_ready = search_ready and components["ollama"].status == "ok"
        return DependencyHealth(search_ready=search_ready, qa_ready=qa_ready, components=components)

    def _database(self) -> ComponentStatus:
        if self.database_ok():
            return ComponentStatus(status="ok", detail=f"SQLite {sqlite3.sqlite_version}")
        return ComponentStatus(status="error", detail="Database unavailable")

    def _fts(self) -> ComponentStatus:
        try:
            with self._sessions() as session:
                rows = session.scalar(text("SELECT count(*) FROM chunk_fts"))
        except SQLAlchemyError as exc:
            return ComponentStatus(status="error", detail=f"FTS5 unavailable: {type(exc).__name__}")
        return ComponentStatus(status="ok", detail=f"{rows} indexed rows")

    def _faiss(self, bound: bool) -> ComponentStatus:
        meta = self._index.metadata()
        return ComponentStatus(
            status="ok" if bound else "error",
            detail=None if bound else "Embedding model changed; a full re-index is required",
            extra={
                "vectors": self._index.store.count,
                "dimension": meta.dimension,
                "index_version": self._index.version_label(),
                "index_type": meta.index_type,
                "faiss_version": faiss.__version__,
            },
        )

    def _embedding_model(self, model_id: str, cached: bool) -> ComponentStatus:
        meta = self._index.metadata()
        return ComponentStatus(
            status="ok" if cached else "error",
            detail=None if cached else _download_hint(model_id),
            extra={
                "model_id": model_id,
                "revision": meta.embedding_revision,
                "dimension": meta.dimension,
                "cached": cached,
            },
        )

    def _reranker(self) -> ComponentStatus:
        if not self._settings.reranker_enabled:
            return ComponentStatus(status="disabled", detail="Reranker is off")
        model_id = str(self._settings.get("indexing", "reranker_model_id"))
        cached = model_cached(model_id)
        return ComponentStatus(
            status="ok" if cached else "error",
            detail=None if cached else _download_hint(model_id),
            extra={"model_id": model_id, "cached": cached},
        )

    def _ocr(self) -> ComponentStatus:
        enabled = bool(self._settings.get("indexing", "ocr_enabled"))
        available = tesseract_available()
        if available:
            status = "ok"
        elif enabled:
            status = "error"
        else:
            status = "disabled"
        return ComponentStatus(
            status=status,
            detail=None if available else "Tesseract not found. Install the tesseract-ocr package.",
            extra={"languages": tesseract_languages() if available else [], "enabled": enabled},
        )

    def _ollama_status(self) -> ComponentStatus:
        health = self._ollama.health()
        if not self._ollama.enabled:
            status = "disabled"
        elif health.reachable and health.model_installed:
            status = "ok"
        else:
            status = "error"
        missing_model = f"Model not installed. Run: ollama pull {self._ollama.model}"
        return ComponentStatus(
            status=status,
            detail=health.error or (None if health.model_installed else missing_model),
            extra={
                "base_url": self._ollama.base_url,
                "model": self._ollama.model,
                "model_installed": health.model_installed,
                "installed_models": health.installed_models,
                "reachable": health.reachable,
            },
        )
