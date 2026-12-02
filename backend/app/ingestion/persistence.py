"""Writes one document's extracted structure, chunks, FTS rows and vectors to the stores.

SQLite and FTS5 are committed in a single transaction; FAISS is updated afterwards. FAISS cannot
join that transaction, so each chunk's embedding is also stored in SQLite and
``retrieval.consistency`` can repair the vector index after a crash between the two steps.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.database.models import Document, DocumentChunk, DocumentSection
from app.database.session import FTS_TABLE
from app.ingestion.analysis import extract_keywords, infer_category, leading_summary
from app.ingestion.chunking.chunker import Chunk
from app.ingestion.extractors.base import ExtractedSection, ExtractionError, ExtractionResult
from app.services.index_service import IndexService

DOCUMENT_ANALYSIS_CHUNKS = 40


@dataclass
class StagedDocument:
    """Everything prepared in memory before any store is touched."""

    extraction: ExtractionResult
    chunks: list[Chunk]
    vectors: np.ndarray


def _indexing_warnings(extraction: ExtractionResult) -> list[str]:
    """Non-fatal notes for the user; a truncated file always carries at least one."""
    warnings = list(dict.fromkeys(extraction.warnings))
    if extraction.truncated and not warnings:
        warnings.append("Only part of this file was indexed because it is very large")
    return warnings


class DocumentIndexWriter:
    """Persists a staged document: SQLite and FTS5 first (one transaction), then FAISS.

    Re-indexing replaces the document's previous sections, chunks and vectors.
    """

    def __init__(self, session_factory: sessionmaker[Session], index: IndexService) -> None:
        self._sessions = session_factory
        self._index = index

    def write(self, document_id: str, staged: StagedDocument, model_id: str) -> None:
        """Replace the document's sections/chunks/FTS rows and vectors with the staged ones."""
        vector_ids = self._index.allocate_vector_ids(len(staged.chunks))
        with self._sessions() as session:
            document = session.get(Document, document_id)
            if document is None or document.status == "deleting":
                raise ExtractionError("DOCUMENT_DELETED", "Document was deleted during indexing")
            old_vector_ids = self._clear_previous(session, document_id)
            section_ids = self._write_sections(session, document_id, staged.extraction.sections)
            self._write_chunks(session, document, staged, section_ids, vector_ids, model_id)
            self._apply_document_metadata(document, staged, model_id)
            session.commit()
        # The relational commit is done; a crash before this point leaves FAISS repairable.
        self._index.remove_vectors(old_vector_ids)
        self._index.add_vectors(vector_ids, staged.vectors)

    # ---- steps ----------------------------------------------------------------------------------
    def _clear_previous(self, session: Session, document_id: str) -> list[int]:
        old_vector_ids = self._index.purge_document_vectors(session, document_id)
        self._index.purge_fts(session, document_id)
        session.query(DocumentChunk).filter_by(document_id=document_id).delete()
        session.query(DocumentSection).filter_by(document_id=document_id).delete()
        return old_vector_ids

    @staticmethod
    def _write_sections(
        session: Session, document_id: str, sections: list[ExtractedSection]
    ) -> dict[int, str]:
        section_ids: dict[int, str] = {}
        for index, section in enumerate(sections):
            summary = leading_summary("\n".join(block.text for block in section.blocks))
            row = DocumentSection(
                document_id=document_id,
                section_index=index,
                heading=section.heading or None,
                summary=summary,
                source_start=section.source_start,
                source_end=section.source_end,
                metadata_json={**section.metadata, "summary_source": "rule"} if summary else None,
            )
            session.add(row)
            session.flush()
            section_ids[index] = row.id
        return section_ids

    @staticmethod
    def _write_chunks(
        session: Session,
        document: Document,
        staged: StagedDocument,
        section_ids: dict[int, str],
        vector_ids: list[int],
        model_id: str,
    ) -> None:
        for chunk, vector_id, vector in zip(staged.chunks, vector_ids, staged.vectors, strict=True):
            row = DocumentChunk(
                document_id=document.id,
                section_id=section_ids.get(chunk.section_index),
                chunk_index=chunk.index,
                text=chunk.text,
                token_count=chunk.token_count,
                page_number=chunk.locator.page_number,
                sheet_name=chunk.locator.sheet_name,
                row_start=chunk.locator.row_start,
                row_end=chunk.locator.row_end,
                char_start=chunk.char_start,
                char_end=chunk.char_end,
                source_locator_json=chunk.locator.to_dict(),
                embedding_model_id=model_id,
                vector_id=vector_id,
                embedding=np.asarray(vector, dtype="float32").tobytes(),
            )
            session.add(row)
            session.flush()
            session.execute(
                text(
                    f"INSERT INTO {FTS_TABLE}(text, filename, chunk_id, document_id) "
                    "VALUES (:text, :filename, :chunk_id, :document_id)"
                ),
                {
                    "text": chunk.text,
                    "filename": document.original_filename,
                    "chunk_id": row.id,
                    "document_id": document.id,
                },
            )

    @staticmethod
    def _apply_document_metadata(document: Document, staged: StagedDocument, model_id: str) -> None:
        """Rule-based, clearly labelled metadata; never treated as verified source evidence."""
        sample = "\n".join(chunk.text for chunk in staged.chunks[:DOCUMENT_ANALYSIS_CHUNKS])
        document.page_count = staged.extraction.page_count or document.page_count
        document.ocr_used = staged.extraction.ocr_used
        document.warnings_json = _indexing_warnings(staged.extraction) or None
        document.category = infer_category(document.original_filename, sample)
        document.keywords_json = extract_keywords(sample)
        document.summary = leading_summary(staged.chunks[0].text)
        document.summary_source = "rule" if document.summary else None
        document.active_embedding_model_id = model_id
