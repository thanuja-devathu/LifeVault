"""Search and question-answering schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from app.schemas.common import ApiModel, CollectionRef, SearchModeLiteral, SourceLocator

SearchText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
QuestionText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
]


class FiltersIn(ApiModel):
    """Search filters; ``file_types`` are extensions without a dot and dates bound ``modified_at``."""

    file_types: list[str] = Field(default_factory=list, max_length=12)
    modified_after: datetime | None = None
    modified_before: datetime | None = None
    collection_id: str | None = None


class SearchRequest(ApiModel):
    """File search request; ``offset`` skips that many ranked documents."""

    query: SearchText
    mode: SearchModeLiteral | None = None
    limit: int | None = Field(default=None, ge=1, le=50)
    offset: int = Field(default=0, ge=0, le=1000)
    sort: Literal["relevance", "newest", "oldest"] = "relevance"
    filters: FiltersIn = Field(default_factory=FiltersIn)


class MatchOut(ApiModel):
    """An additional strong chunk from the same document; ``score`` is a ranking score."""

    chunk_id: str
    snippet: str
    source: SourceLocator
    score: float | None = None


class SearchResultOut(ApiModel):
    """One matching document, represented by its best chunk.

    ``rank`` is the 1-based position across the whole result set. ``score`` is a ranking score
    (``score_label`` names it, e.g. RRF), never a probability.
    """

    document_id: str
    filename: str
    extension: str
    mime_type: str
    file_size_bytes: int
    created_at: datetime
    modified_at: datetime
    chunk_id: str
    snippet: str
    highlight_terms: list[str]
    source: SourceLocator
    rank: int
    score: float | None
    score_label: str | None
    matches: list[MatchOut]
    collections: list[CollectionRef]


class Facets(ApiModel):
    """Result counts per file extension, ignoring the file-type filter."""

    file_types: dict[str, int]


class SearchResponse(ApiModel):
    """A page of search results.

    ``mode`` is the mode actually used (it may fall back; see ``warnings``). ``total`` counts
    matching documents before pagination. ``latency_ms`` and ``timings`` are in milliseconds.
    """

    query: str
    mode: SearchModeLiteral
    filters: dict[str, object]
    results: list[SearchResultOut]
    total: int
    latency_ms: float
    index_version: str | None
    facets: Facets
    timings: dict[str, float]
    warnings: list[str] = Field(default_factory=list)


class HistoryItem(ApiModel):
    """A remembered search query."""

    id: int
    query: str
    created_at: datetime


class HistoryResponse(ApiModel):
    """Recent search queries, newest first."""

    items: list[HistoryItem]


class AnswerRequest(ApiModel):
    """A question to answer from the indexed files; ``limit`` caps the passages retrieved."""

    question: QuestionText
    mode: SearchModeLiteral | None = None
    limit: int | None = Field(default=None, ge=1, le=30)
    filters: FiltersIn = Field(default_factory=FiltersIn)


class CitationOut(ApiModel):
    """A retrieved passage supplied to the model; ``cited`` is true if the answer references it."""

    citation_id: str
    document_id: str
    filename: str
    source: SourceLocator
    chunk_id: str
    excerpt: str
    cited: bool


class AnswerRetrieval(ApiModel):
    """How evidence was retrieved for an answer; ``latency_ms`` is in milliseconds."""

    mode: SearchModeLiteral
    latency_ms: float
    candidate_count: int
    index_version: str | None


class AnswerResponse(ApiModel):
    """An answer grounded in cited passages, or an ``insufficient_evidence`` notice.

    ``generation_latency_ms`` is the model time in milliseconds (0 when the model was not called).
    """

    answer: str | None
    status: Literal["answered", "insufficient_evidence"]
    citations: list[CitationOut]
    model: str
    retrieval: AnswerRetrieval
    generation_latency_ms: float
    warnings: list[str] = Field(default_factory=list)
