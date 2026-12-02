"""Result types returned by the shared retrieval pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.retrieval.query_parser import ParsedQuery
from app.retrieval.types import SearchMode

SCORE_LABELS = {
    "keyword": "BM25 ranking score",
    "semantic": "Cosine similarity (ranking score)",
    "hybrid": "RRF ranking score",
    "rerank": "Reranker ranking score",
}


@dataclass
class ResolvedChunk:
    """A ranked chunk joined with its document metadata and source location."""

    chunk_id: str
    rank: int
    score: float
    score_label: str
    document_id: str
    filename: str
    extension: str
    mime_type: str
    file_size_bytes: int
    created_at: datetime
    modified_at: datetime
    text: str
    locator: dict[str, Any]
    category: str | None = None
    keywords: tuple[str, ...] = ()
    ranks: dict[str, int] = field(default_factory=dict)


@dataclass
class RetrievalResult:
    """Outcome of one retrieval: ranked chunks plus how they were produced.

    ``mode_used`` is the mode actually run: it falls back to keyword when a stage was unavailable
    (see ``warnings``). ``candidate_count`` is the pre-resolution ranked list size and ``timings``
    are per-stage durations in milliseconds.
    """

    query: ParsedQuery
    mode_used: SearchMode
    chunks: list[ResolvedChunk]
    timings: dict[str, float]
    warnings: list[str]
    candidate_count: int
    index_version: str | None
