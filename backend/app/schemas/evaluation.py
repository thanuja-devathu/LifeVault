"""Evaluation dataset, run and result schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import Field

from app.schemas.common import ApiModel, SearchModeLiteral


class EvalQueryIn(ApiModel):
    """A labelled query; ``relevant_filenames`` are resolved to document IDs on creation."""

    query: str = Field(min_length=1, max_length=500)
    category: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(default=None, max_length=2000)
    filters: dict[str, Any] | None = None
    relevant_document_ids: list[str] = Field(default_factory=list)
    relevant_filenames: list[str] = Field(default_factory=list)
    relevant_chunk_ids: list[str] = Field(default_factory=list)


class EvalDatasetIn(ApiModel):
    """Request to create an evaluation dataset of labelled queries."""

    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    queries: list[EvalQueryIn] = Field(min_length=1, max_length=1000)


class EvalQueryOut(ApiModel):
    """A stored labelled query with stable filename and document/chunk relevance labels."""

    id: str
    query: str
    category: str | None
    notes: str | None
    filters: dict[str, Any] | None
    relevant_document_ids: list[str]
    relevant_filenames: list[str]
    relevant_chunk_ids: list[str]


class EvalDatasetOut(ApiModel):
    """An evaluation dataset; ``queries`` is included only when a single dataset is fetched."""

    id: str
    name: str
    description: str | None
    created_at: datetime
    query_count: int
    queries: list[EvalQueryOut] | None = None


class EvalDatasetList(ApiModel):
    """All evaluation datasets, without their queries."""

    items: list[EvalDatasetOut]


class EvalRunIn(ApiModel):
    """Request to run a dataset at cut-off ``k``; null ``methods`` means keyword, semantic, hybrid."""

    dataset_id: str
    k: int = Field(default=5, ge=1, le=50)
    methods: list[SearchModeLiteral] | None = None


class EvalMethodResult(ApiModel):
    """Metrics averaged over labelled queries for one method; latencies are in milliseconds.

    Queries without relevance labels are excluded from the averages and counted separately.
    """

    method: SearchModeLiteral
    precision_at_k: float
    recall_at_k: float
    mrr: float
    ndcg_at_k: float
    latency_mean_ms: float
    latency_median_ms: float
    latency_p95_ms: float
    queries_evaluated: int
    queries_without_labels: int


class EvalPerQuery(ApiModel):
    """Result of one query under one method; ``recall`` is null when no relevant items are known."""

    query_id: str
    query: str
    method: SearchModeLiteral
    ranked_document_ids: list[str]
    precision: float
    recall: float | None
    reciprocal_rank: float
    latency_ms: float


class EvalRunOut(ApiModel):
    """A completed evaluation run; ``config`` snapshots the retrieval settings used.

    ``per_query`` is included only when a single run is fetched; ``duration_ms`` is milliseconds.
    """

    id: str
    dataset_id: str | None
    dataset_name: str
    created_at: datetime
    k: int
    query_count: int
    duration_ms: float
    config: dict[str, Any]
    methods: list[EvalMethodResult]
    per_query: list[EvalPerQuery] | None = None


class EvalRunList(ApiModel):
    """Recent evaluation runs, newest first, without per-query detail."""

    items: list[EvalRunOut]
