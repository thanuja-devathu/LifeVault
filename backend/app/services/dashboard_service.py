"""Dashboard summary and analytics overview, computed from real database state."""

from __future__ import annotations

from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.database.models import Document, DocumentChunk, EvaluationDataset, EvaluationRun
from app.database.repositories.documents import DocumentRepository
from app.evaluation.reports import run_out
from app.schemas.dashboard import AnalyticsOverview, DashboardSummary, IndexStats
from app.services.index_service import IndexService
from app.services.storage_usage import StorageUsage

IN_PROGRESS_STATUSES = ("queued", "validating", "extracting", "chunking", "embedding", "indexing")
RECENT_FILES_LIMIT = 5

IndexStatus = Literal["empty", "idle", "indexing", "error"]


def derive_index_status(*, total: int, in_progress: int, indexed: int, failed: int) -> IndexStatus:
    if total == 0:
        return "empty"
    if in_progress:
        return "indexing"
    if failed and not indexed:
        return "error"
    return "idle"


class DashboardService:
    """Builds the dashboard and analytics payloads from live counts in SQLite and the index."""

    def __init__(
        self, session_factory: sessionmaker[Session], index: IndexService, usage: StorageUsage
    ) -> None:
        self._sessions = session_factory
        self._index = index
        self._usage = usage

    def summary(self) -> DashboardSummary:
        with self._sessions() as session:
            counts = dict(
                session.execute(
                    select(Document.status, func.count()).group_by(Document.status)
                ).all()
            )
            chunks = int(session.scalar(select(func.count()).select_from(DocumentChunk)) or 0)
            last_indexed = session.scalar(select(func.max(Document.indexed_at)))
            recent = list(
                session.scalars(
                    select(Document)
                    .where(Document.status != "deleting")
                    .order_by(Document.created_at.desc())
                    .limit(RECENT_FILES_LIMIT)
                )
            )
            recent_dtos = DocumentRepository(session).to_out(recent)
        in_progress = sum(counts.get(status, 0) for status in IN_PROGRESS_STATUSES)
        used_bytes = self._usage.used_bytes()
        return DashboardSummary(
            files_total=sum(counts.values()),
            files_indexed=counts.get("indexed", 0),
            files_failed=counts.get("failed", 0),
            files_in_progress=in_progress,
            text_chunks=chunks,
            storage_used_bytes=used_bytes,
            storage_budget_bytes=self._usage.budget_bytes(used_bytes),
            index_status=derive_index_status(
                total=sum(counts.values()),
                in_progress=in_progress,
                indexed=counts.get("indexed", 0),
                failed=counts.get("failed", 0),
            ),
            last_indexed_at=last_indexed,
            recent_files=recent_dtos,
        )

    def analytics(self) -> AnalyticsOverview:
        with self._sessions() as session:
            type_counts = dict(
                session.execute(
                    select(Document.extension, func.count())
                    .where(Document.status == "indexed")
                    .group_by(Document.extension)
                ).all()
            )
            documents = self._count(session, Document)
            chunks = self._count(session, DocumentChunk)
            datasets = self._count(session, EvaluationDataset)
            runs = self._count(session, EvaluationRun)
            latest = session.scalar(
                select(EvaluationRun).order_by(EvaluationRun.created_at.desc()).limit(1)
            )
            latest_dto = run_out(latest, include_per_query=False) if latest else None
        meta = self._index.metadata()
        return AnalyticsOverview(
            documents=documents,
            chunks=chunks,
            storage_used_bytes=self._usage.used_bytes(),
            file_type_counts=type_counts,
            index=IndexStats(
                version=self._index.version_label(),
                embedding_model_id=meta.embedding_model_id,
                dimension=meta.dimension,
                vector_count=self._index.store.count,
                index_type=meta.index_type if meta.embedding_model_id else None,
            ),
            dataset_count=datasets,
            run_count=runs,
            latest_run=latest_dto,
        )

    @staticmethod
    def _count(session: Session, model: type) -> int:
        return int(session.scalar(select(func.count()).select_from(model)) or 0)
