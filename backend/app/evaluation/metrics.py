"""Retrieval metrics: Precision@K, Recall@K, MRR, NDCG@K and latency summaries."""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from collections.abc import Set as AbstractSet


def precision_at_k(ranked: Sequence[str], relevant: AbstractSet[str], cutoff: int) -> float:
    """Relevant results in the top K divided by K (fixed denominator)."""
    if cutoff <= 0:
        raise ValueError("k must be positive")
    return len([document_id for document_id in ranked[:cutoff] if document_id in relevant]) / cutoff


def recall_at_k(ranked: Sequence[str], relevant: AbstractSet[str], cutoff: int) -> float:
    if not relevant:
        raise ValueError("recall is undefined without known relevant items")
    return len([document_id for document_id in ranked[:cutoff] if document_id in relevant]) / len(
        relevant
    )


def reciprocal_rank(ranked: Sequence[str], relevant: AbstractSet[str]) -> float:
    for position, doc_id in enumerate(ranked, start=1):
        if doc_id in relevant:
            return 1.0 / position
    return 0.0


def ndcg_at_k(ranked: Sequence[str], relevant: AbstractSet[str], cutoff: int) -> float:
    """Binary-relevance NDCG@K."""
    dcg = sum(
        1.0 / math.log2(i + 1)
        for i, document_id in enumerate(ranked[:cutoff], start=1)
        if document_id in relevant
    )
    ideal_hits = min(len(relevant), cutoff)
    idcg = sum(1.0 / math.log2(i + 1) for i in range(1, ideal_hits + 1))
    return dcg / idcg if idcg else 0.0


def percentile(values: Sequence[float], percent: float) -> float:
    """Nearest-rank percentile."""
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(1, math.ceil(percent / 100.0 * len(ordered)))
    return ordered[rank - 1]


def mean(values: Sequence[float]) -> float:
    return statistics.fmean(values) if values else 0.0


def median(values: Sequence[float]) -> float:
    return statistics.median(values) if values else 0.0
