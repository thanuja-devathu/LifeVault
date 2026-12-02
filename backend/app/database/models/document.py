"""Document, section and chunk tables (the canonical content store)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, ForeignKey, Index, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, UTCDateTime, new_id, utcnow

if TYPE_CHECKING:
    from app.database.models.collection import Collection


class Document(Base):
    """An uploaded file and its extracted metadata.

    ``status`` is ``queued``, then one pipeline stage (``validating``, ``extracting``,
    ``chunking``, ``embedding``, ``indexing``), then ``indexed`` or ``failed``; ``deleting`` marks a
    document being removed, which in-flight indexing must not overwrite. ``stored_relative_path`` is
    relative to the upload directory. ``summary_source`` records how ``summary`` was produced and
    ``warnings_json`` holds non-fatal indexing notes (for example a file that was only partly
    indexed).
    """

    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    original_filename: Mapped[str] = mapped_column(String(512))
    stored_relative_path: Mapped[str] = mapped_column(String(512))
    extension: Mapped[str] = mapped_column(String(16), index=True)
    mime_type: Mapped[str] = mapped_column(String(128))
    file_size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    modified_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    indexed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    language: Mapped[str | None] = mapped_column(String(16), nullable=True)
    category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary_source: Mapped[str | None] = mapped_column(String(16), nullable=True)
    keywords_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    ocr_used: Mapped[bool] = mapped_column(default=False)
    warnings_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    active_embedding_model_id: Mapped[str | None] = mapped_column(String(256), nullable=True)

    sections: Mapped[list[DocumentSection]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True
    )
    chunks: Mapped[list[DocumentChunk]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True
    )
    collections: Mapped[list[Collection]] = relationship(
        secondary="document_collections", back_populates="documents"
    )


class DocumentSection(Base):
    """A heading-delimited part of a document; ``section_index`` is unique per document."""

    __tablename__ = "document_sections"
    __table_args__ = (UniqueConstraint("document_id", "section_index"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    section_index: Mapped[int] = mapped_column(Integer)
    heading: Mapped[str | None] = mapped_column(String(512), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    document: Mapped[Document] = relationship(back_populates="sections")


class DocumentChunk(Base):
    """An indexable passage of a document, the unit of keyword and semantic retrieval.

    ``vector_id`` is the chunk's unique ID in the FAISS index and ``embedding`` holds the same
    vector, so the derived FAISS index can be rebuilt from SQLite. Both are null until embedded.
    ``page_number``, ``sheet_name`` and ``row_start``/``row_end`` locate the chunk in its source.
    """

    __tablename__ = "document_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "chunk_index"),
        Index("ix_document_chunks_vector_id", "vector_id", unique=True),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    section_id: Mapped[str | None] = mapped_column(
        ForeignKey("document_sections.id", ondelete="SET NULL"), nullable=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    token_count: Mapped[int] = mapped_column(Integer)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sheet_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    row_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    row_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Character offsets into the document's extracted text (approximate for split paragraphs).
    char_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    char_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_locator_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    embedding_model_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    vector_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # float32 vector kept so FAISS can always be rebuilt from SQLite without re-embedding.
    embedding: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    document: Mapped[Document] = relationship(back_populates="chunks")
