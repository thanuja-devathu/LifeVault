"""Data types and helpers for evaluation runs: labelled queries, per-method outcomes, snapshots."""

from __future__ import annotations

import os
import platform
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import psutil

from app.database.models import EvaluationResult
from app.evaluation.metrics import mean, median, percentile
from app.retrieval.filters import SearchFilters
from app.schemas.common import SearchModeLiteral
from app.schemas.evaluation import EvalMethodResult


@dataclass(frozen=True)
class LabelledQuery:
    """A dataset query with filters and the set of document IDs judged relevant to it."""

    id: str
    text: str
    filters: SearchFilters
    relevant_document_ids: frozenset[str]


@dataclass
class MethodOutcome:
    """Per-query scores and persisted rows for one retrieval method."""

    method: SearchModeLiteral
    precisions: list[float] = field(default_factory=list)
    recalls: list[float] = field(default_factory=list)
    reciprocal_ranks: list[float] = field(default_factory=list)
    ndcgs: list[float] = field(default_factory=list)
    latencies_ms: list[float] = field(default_factory=list)
    unlabelled: int = 0
    rows: list[EvaluationResult] = field(default_factory=list)

    def summary(self) -> EvalMethodResult:
        return EvalMethodResult(
            method=self.method,
            precision_at_k=round(mean(self.precisions), 4),
            recall_at_k=round(mean(self.recalls), 4),
            mrr=round(mean(self.reciprocal_ranks), 4),
            ndcg_at_k=round(mean(self.ndcgs), 4),
            latency_mean_ms=round(mean(self.latencies_ms), 2),
            latency_median_ms=round(median(self.latencies_ms), 2),
            latency_p95_ms=round(percentile(self.latencies_ms, 95), 2),
            queries_evaluated=len(self.precisions),
            queries_without_labels=self.unlabelled,
        )


def parse_filters(stored_filters: dict[str, Any] | None) -> SearchFilters:
    stored_filters = stored_filters or {}

    def to_datetime(value: object) -> datetime | None:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")) if value else None

    return SearchFilters(
        file_types=list(stored_filters.get("file_types") or []),
        modified_after=to_datetime(stored_filters.get("modified_after")),
        modified_before=to_datetime(stored_filters.get("modified_before")),
        collection_id=stored_filters.get("collection_id"),
    )


def machine_description() -> str:
    memory_gb = psutil.virtual_memory().total / 1024**3
    return (
        f"{platform.system()} {platform.machine()}, {os.cpu_count()} logical CPUs, "
        f"{memory_gb:.0f} GB RAM, Python {platform.python_version()}"
    )
