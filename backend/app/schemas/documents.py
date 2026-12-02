"""Document, upload, job and content schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from app.schemas.common import ApiModel, DocumentOut, ErrorBody, FileStatus, SourceLocator


class DuplicateRef(ApiModel):
    """The already-stored document that an uploaded file duplicates (same SHA-256)."""

    id: str
    original_filename: str


class UploadItem(ApiModel):
    """Per-file upload result; one rejected file never fails the rest of the batch."""

    filename: str
    outcome: Literal["accepted", "duplicate", "rejected"]
    document: DocumentOut | None = None
    job_id: str | None = None
    duplicate_of: DuplicateRef | None = None
    error: ErrorBody | None = None


class UploadResponse(ApiModel):
    """Outcomes of an upload request, in the order the files were sent."""

    items: list[UploadItem]


class JobOut(ApiModel):
    """An ingestion job; ``progress_value`` (0-1) is set only when measured, ``metrics`` are timings."""

    id: str
    document_id: str | None
    filename: str | None
    status: Literal["queued", "running", "completed", "failed"]
    current_stage: FileStatus | None
    progress_value: float | None
    started_at: datetime | None
    completed_at: datetime | None
    error_code: str | None
    error_message: str | None
    retry_count: int
    metrics: dict[str, float] = Field(default_factory=dict)


class JobList(ApiModel):
    """Recent ingestion jobs."""

    items: list[JobOut]


class ContentBlock(ApiModel):
    """A passage of extracted text with its source location, for the text viewer."""

    locator: SourceLocator
    text: str
    heading: str | None = None


class SheetRow(ApiModel):
    """A data row; ``row_number`` is the 1-based row in the source sheet (header is the first row)."""

    row_number: int
    cells: list[str]


class SheetPreview(ApiModel):
    """A window of one sheet's data rows, excluding the header.

    ``offset`` is a 0-based index into the data rows and ``total_rows`` counts them.
    """

    name: str
    columns: list[str]
    rows: list[SheetRow]
    total_rows: int
    offset: int
    truncated: bool


class DocumentContent(ApiModel):
    """Viewer payload; ``preview`` selects the native file, text ``blocks`` or spreadsheet ``sheets``."""

    document: DocumentOut
    preview: Literal["pdf", "image", "text", "table"]
    file_url: str | None = None
    blocks: list[ContentBlock] = Field(default_factory=list)
    sheets: list[SheetPreview] = Field(default_factory=list)


class DocumentMatch(ApiModel):
    """A chunk of one document matching a query; ``score`` is a ranking score, not a probability."""

    chunk_id: str
    snippet: str
    source: SourceLocator
    score: float | None = None


class DocumentMatches(ApiModel):
    """Best-matching chunks within a single document, best first."""

    items: list[DocumentMatch]


class DocumentRename(ApiModel):
    """Request to change a document's display name (must keep its file extension)."""

    display_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)
    ]


class BulkDeleteRequest(ApiModel):
    """Request to delete up to 500 documents by ID."""

    ids: list[str] = Field(min_length=1, max_length=500)


class BulkDeleteResponse(ApiModel):
    """Number of documents deleted."""

    deleted: int


class RebuildResponse(ApiModel):
    """Number of documents re-queued for indexing by a rebuild."""

    queued: int
