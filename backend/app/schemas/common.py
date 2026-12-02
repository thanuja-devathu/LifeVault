"""Common response types shared across schemas (mirrors docs/api.md)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")

FileStatus = Literal[
    "queued",
    "validating",
    "extracting",
    "chunking",
    "embedding",
    "indexing",
    "indexed",
    "failed",
    "deleting",
]
SearchModeLiteral = Literal["keyword", "semantic", "hybrid", "hybrid_rerank"]


class ApiModel(BaseModel):
    """Base for API schemas; attribute access is enabled so ORM objects validate directly."""

    model_config = ConfigDict(from_attributes=True)


class SourceLocator(ApiModel):
    """Where a passage came from; page, row and line numbers are 1-based and all but label optional."""

    label: str = "Document"
    page_number: int | None = None
    sheet_name: str | None = None
    row_start: int | None = None
    row_end: int | None = None
    heading: str | None = None
    paragraph_start: int | None = None
    paragraph_end: int | None = None
    line_start: int | None = None
    line_end: int | None = None
    ocr: bool = False


class CollectionRef(ApiModel):
    """Lightweight reference to a collection (ID and display name)."""

    id: str
    name: str


class Page(ApiModel, Generic[T]):
    """One page of ``items``; ``total`` is the item count across all pages."""

    items: list[T]
    total: int
    page: int
    page_size: int


class DocumentOut(ApiModel):
    """A document with its indexing status and generated metadata.

    ``category`` and ``keywords`` are rule-based; ``summary_source`` says how ``summary`` was made.
    ``warnings`` lists non-fatal indexing notes (e.g. only the first rows were indexed).
    ``can_preview_native`` is true when the original file can be served inline (PDF and images).
    """

    id: str
    original_filename: str
    extension: str
    mime_type: str
    file_size_bytes: int
    sha256: str
    created_at: datetime
    modified_at: datetime
    indexed_at: datetime | None
    status: FileStatus
    page_count: int | None
    language: str | None
    category: str | None
    summary: str | None
    summary_source: Literal["generated", "rule", "user"] | None
    keywords: list[str] = Field(default_factory=list)
    error_code: str | None
    error_message: str | None
    chunk_count: int
    ocr_used: bool
    warnings: list[str] = Field(default_factory=list)
    collections: list[CollectionRef] = Field(default_factory=list)
    job_id: str | None
    can_preview_native: bool


class ErrorBody(ApiModel):
    """Machine-readable ``code`` and human-readable ``message`` for a per-item failure."""

    code: str
    message: str


def locator_model(stored_locator: dict[str, Any] | None) -> SourceLocator:
    """Build a ``SourceLocator`` from a stored locator dict (``None`` yields the defaults)."""
    return SourceLocator(**(stored_locator or {}))
