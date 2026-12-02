"""Dashboard and analytics overview schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from app.schemas.common import ApiModel, DocumentOut
from app.schemas.evaluation import EvalRunOut


class DashboardSummary(ApiModel):
    """Home-page overview; ``index_status`` is derived from file statuses and sizes are in bytes."""

    files_total: int
    files_indexed: int
    files_failed: int
    files_in_progress: int
    text_chunks: int
    storage_used_bytes: int
    storage_budget_bytes: int | None
    index_status: Literal["empty", "idle", "indexing", "error"]
    last_indexed_at: datetime | None
    recent_files: list[DocumentOut]


class IndexStats(ApiModel):
    """State of the vector index; ``version`` is null until an embedding model is bound."""

    version: str | None
    embedding_model_id: str | None
    dimension: int | None
    vector_count: int
    index_type: str | None


class AnalyticsOverview(ApiModel):
    """Corpus, index and evaluation totals for the analytics page; sizes are in bytes."""

    documents: int
    chunks: int
    storage_used_bytes: int
    file_type_counts: dict[str, int]
    index: IndexStats
    dataset_count: int
    run_count: int
    latest_run: EvalRunOut | None
