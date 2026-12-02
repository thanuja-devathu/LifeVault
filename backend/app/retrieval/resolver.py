"""Resolves ranked chunk IDs into chunks joined with their document metadata."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.database.models import Document, DocumentChunk
from app.retrieval.results import SCORE_LABELS, ResolvedChunk
from app.retrieval.types import RankedChunk


class ChunkResolver:
    """Loads chunk text and document metadata for ranked chunk IDs from SQLite."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sessions = session_factory

    def texts(self, chunk_ids: list[str]) -> dict[str, str]:
        with self._sessions() as session:
            rows = session.execute(
                select(DocumentChunk.id, DocumentChunk.text).where(DocumentChunk.id.in_(chunk_ids))
            ).all()
        return {row[0]: row[1] for row in rows}

    def resolve(self, ranked: list[RankedChunk]) -> list[ResolvedChunk]:
        """Join ranked chunks with documents, silently dropping chunks deleted since ranking."""
        if not ranked:
            return []
        with self._sessions() as session:
            rows = session.execute(
                select(DocumentChunk, Document)
                .join(Document, Document.id == DocumentChunk.document_id)
                .where(DocumentChunk.id.in_([ranked_chunk.chunk_id for ranked_chunk in ranked]))
            ).all()
        by_id = {chunk.id: (chunk, doc) for chunk, doc in rows}
        resolved: list[ResolvedChunk] = []
        for ranked_chunk in ranked:
            pair = by_id.get(ranked_chunk.chunk_id)
            if pair is None:
                continue
            chunk, doc = pair
            resolved.append(
                ResolvedChunk(
                    chunk_id=chunk.id,
                    rank=len(resolved) + 1,
                    score=float(ranked_chunk.score),
                    score_label=SCORE_LABELS[ranked_chunk.source],
                    document_id=doc.id,
                    filename=doc.original_filename,
                    extension=doc.extension,
                    mime_type=doc.mime_type,
                    file_size_bytes=doc.file_size_bytes,
                    created_at=doc.created_at,
                    modified_at=doc.modified_at,
                    text=chunk.text,
                    locator=chunk.source_locator_json,
                    category=doc.category,
                    keywords=tuple(doc.keywords_json or ()),
                    ranks=ranked_chunk.ranks,
                )
            )
        return resolved
