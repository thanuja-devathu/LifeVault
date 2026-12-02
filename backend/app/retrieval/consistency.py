"""Consistency between SQLite chunks, the FTS5 index and the FAISS vector index.

SQLite is the source of truth. FTS rows are re-created from chunk text and FAISS vectors from the
float32 embeddings stored next to each chunk, so both derived indexes can always be repaired.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.logging import get_logger
from app.database.models import Document, DocumentChunk
from app.database.session import FTS_TABLE
from app.storage.vector_store import VectorStore

log = get_logger("consistency")


@dataclass
class ConsistencyReport:
    """Counts of mismatches between SQLite chunks, FTS5 rows and FAISS vectors, plus repair notes."""

    sqlite_chunks: int = 0
    fts_rows: int = 0
    faiss_vectors: int = 0
    missing_in_faiss: int = 0
    extra_in_faiss: int = 0
    missing_in_fts: int = 0
    orphan_fts: int = 0
    chunks_without_vectors: int = 0
    repaired: bool = False
    details: list[str] = field(default_factory=list)

    @property
    def consistent(self) -> bool:
        return not (
            self.missing_in_faiss
            or self.extra_in_faiss
            or self.missing_in_fts
            or self.orphan_fts
            or self.chunks_without_vectors
        )

    def as_dict(self) -> dict[str, Any]:
        return {**self.__dict__, "consistent": self.consistent}


@dataclass
class _Findings:
    chunk_ids: set[str]
    fts_ids: set[str]
    missing_vectors: set[int]
    extra_vectors: set[int]


class ConsistencyChecker:
    """Detects and repairs drift of the FTS5 and FAISS indexes from SQLite chunk rows.

    Repair never modifies chunks: stray entries are removed and missing ones rebuilt from SQLite.
    """

    def __init__(self, session_factory: sessionmaker[Session], store: VectorStore) -> None:
        self._sessions = session_factory
        self._store = store

    def check(self, model_id: str | None, repair: bool) -> tuple[ConsistencyReport, bool]:
        """Compare the three stores; optionally repair.

        Returns the report and whether the FAISS index changed (the caller must persist it).
        """
        report = ConsistencyReport()
        with self._sessions() as session:
            findings = self._inspect(session, model_id, report)
            if not repair or report.consistent:
                return report, False
            faiss_changed = self._repair(session, report, findings)
            session.commit()
        report.repaired = True
        log.warning("Index consistency repaired: %s", "; ".join(report.details))
        return report, faiss_changed

    # ---- inspection -----------------------------------------------------------------------------
    def _inspect(
        self, session: Session, model_id: str | None, report: ConsistencyReport
    ) -> _Findings:
        chunk_ids = {row[0] for row in session.execute(select(DocumentChunk.id))}
        fts_ids = {row[0] for row in session.execute(text(f"SELECT chunk_id FROM {FTS_TABLE}"))}
        expected = self._expected_vectors(session, model_id, report)
        faiss_ids = self._store.ids()
        missing, extra = set(expected) - faiss_ids, faiss_ids - set(expected)

        report.sqlite_chunks = len(chunk_ids)
        report.fts_rows = len(fts_ids)
        report.faiss_vectors = len(faiss_ids)
        report.missing_in_faiss = len(missing)
        report.extra_in_faiss = len(extra)
        report.missing_in_fts = len(chunk_ids - fts_ids)
        report.orphan_fts = len(fts_ids - chunk_ids)
        return _Findings(chunk_ids, fts_ids, missing, extra)

    @staticmethod
    def _expected_vectors(
        session: Session, model_id: str | None, report: ConsistencyReport
    ) -> dict[int, str]:
        """vector_id -> chunk_id for chunks that should have a vector in the active index."""
        if not model_id:
            return {}
        rows = session.execute(
            select(DocumentChunk.vector_id, DocumentChunk.id).where(
                DocumentChunk.embedding_model_id == model_id,
                DocumentChunk.vector_id.is_not(None),
            )
        )
        report.chunks_without_vectors = int(
            session.scalar(
                select(func.count())
                .select_from(DocumentChunk)
                .where(
                    DocumentChunk.embedding_model_id == model_id,
                    DocumentChunk.vector_id.is_(None),
                )
            )
            or 0
        )
        return {int(vector_id): str(chunk_id) for vector_id, chunk_id in rows if vector_id}

    # ---- repair ---------------------------------------------------------------------------------
    def _repair(self, session: Session, report: ConsistencyReport, findings: _Findings) -> bool:
        faiss_changed = self._repair_vectors(session, report, findings)
        self._repair_fts(session, report, findings)
        return faiss_changed

    def _repair_vectors(
        self, session: Session, report: ConsistencyReport, findings: _Findings
    ) -> bool:
        changed = False
        if findings.extra_vectors:
            self._store.remove(sorted(findings.extra_vectors))
            report.details.append(f"removed {len(findings.extra_vectors)} stray vectors from FAISS")
            changed = True
        if findings.missing_vectors:
            rows = session.execute(
                select(DocumentChunk.vector_id, DocumentChunk.embedding).where(
                    DocumentChunk.vector_id.in_(sorted(findings.missing_vectors))
                )
            ).all()
            usable = [
                (int(vector_id), blob) for vector_id, blob in rows if blob and vector_id is not None
            ]
            if usable:
                vectors = np.vstack([np.frombuffer(blob, dtype="float32") for _, blob in usable])
                self._store.add([vector_id for vector_id, _ in usable], vectors)
                report.details.append(f"re-added {len(usable)} vectors from stored embeddings")
                changed = True
            lost = len(findings.missing_vectors) - len(usable)
            if lost:
                report.details.append(f"{lost} chunks have no stored embedding; re-index needed")
        return changed

    @staticmethod
    def _repair_fts(session: Session, report: ConsistencyReport, findings: _Findings) -> None:
        orphans = findings.fts_ids - findings.chunk_ids
        for chunk_id in orphans:
            session.execute(text(f"DELETE FROM {FTS_TABLE} WHERE chunk_id = :c"), {"c": chunk_id})
        if orphans:
            report.details.append(f"removed {len(orphans)} orphan FTS rows")

        absent = findings.chunk_ids - findings.fts_ids
        if not absent:
            return
        rows = session.execute(
            select(
                DocumentChunk.id,
                DocumentChunk.document_id,
                DocumentChunk.text,
                Document.original_filename,
            )
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(DocumentChunk.id.in_(absent))
        ).all()
        for chunk_id, document_id, body, filename in rows:
            session.execute(
                text(
                    f"INSERT INTO {FTS_TABLE}(text, filename, chunk_id, document_id) "
                    "VALUES (:t, :f, :c, :d)"
                ),
                {"t": body, "f": filename, "c": chunk_id, "d": document_id},
            )
        report.details.append(f"re-created {len(rows)} missing FTS rows")
