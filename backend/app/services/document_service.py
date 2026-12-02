"""Document lifecycle: queries, rename, re-index, deletion and full index rebuild."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import NotFoundError, ValidationFailed
from app.core.logging import get_logger
from app.database.models import Document, IngestionJob
from app.database.repositories.documents import DocumentListQuery, DocumentRepository
from app.database.session import FTS_TABLE
from app.ingestion.orchestrator import IngestionOrchestrator
from app.schemas.common import DocumentOut, Page
from app.services.index_service import IndexService
from app.services.settings_service import SettingsService
from app.storage.file_store import FileStore

log = get_logger("documents")

MAX_DISPLAY_NAME_LENGTH = 255
FORBIDDEN_NAME_CHARS = frozenset("/\\\x00")


@dataclass(frozen=True)
class OriginalFile:
    """Location and metadata needed to serve the stored original."""

    path: Path
    filename: str
    mime_type: str
    extension: str


class DocumentService:
    """Reads and mutates documents: rename, re-index, delete and whole-corpus rebuild.

    Deleting marks the document ``deleting`` first so concurrent indexing cannot resurrect its
    rows, then removes it from SQLite, FTS5, FAISS and disk.
    """

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        files: FileStore,
        index: IndexService,
        orchestrator: IngestionOrchestrator,
        settings: SettingsService,
    ) -> None:
        self._sessions = session_factory
        self._files = files
        self._index = index
        self._orchestrator = orchestrator
        self._settings = settings

    # ---- queries --------------------------------------------------------------------------------
    def get(self, document_id: str) -> DocumentOut:
        with self._sessions() as session:
            repo = DocumentRepository(session)
            document = repo.get(document_id)
            if document is None:
                raise NotFoundError("Document not found")
            return repo.to_out_one(document)

    def list_page(self, query: DocumentListQuery) -> Page[DocumentOut]:
        with self._sessions() as session:
            repo = DocumentRepository(session)
            documents, total = repo.list_documents(query)
            return Page(
                items=repo.to_out(documents),
                total=total,
                page=query.page,
                page_size=query.page_size,
            )

    def original_file(self, document_id: str) -> OriginalFile:
        with self._sessions() as session:
            document = session.get(Document, document_id)
            if document is None or document.status == "deleting":
                raise NotFoundError("Document not found")
            path = self._files.resolve(document.stored_relative_path)
            if not path.exists():
                raise NotFoundError("The original file is missing from storage")
            return OriginalFile(
                path, document.original_filename, document.mime_type, document.extension
            )

    # ---- rename -----------------------------------------------------------------------------------
    def rename(self, document_id: str, display_name: str) -> DocumentOut:
        """Change the display name (not the stored file). The extension must stay the same."""
        name = display_name.strip()
        if not name or len(name) > MAX_DISPLAY_NAME_LENGTH:
            raise ValidationFailed(f"Name must be 1–{MAX_DISPLAY_NAME_LENGTH} characters")
        if FORBIDDEN_NAME_CHARS & set(name):
            raise ValidationFailed("Name must not contain path separators")
        with self._sessions() as session:
            document = session.get(Document, document_id)
            if document is None or document.status == "deleting":
                raise NotFoundError("Document not found")
            if not name.lower().endswith(f".{document.extension}"):
                raise ValidationFailed(f"The name must keep the .{document.extension} extension")
            document.original_filename = name
            session.execute(
                text(f"UPDATE {FTS_TABLE} SET filename = :name WHERE document_id = :id"),
                {"name": name, "id": document_id},
            )
            session.commit()
            return DocumentRepository(session).to_out_one(document)

    # ---- re-index / delete ----------------------------------------------------------------------
    def reindex(self, document_id: str) -> DocumentOut:
        with self._sessions() as session:
            document = session.get(Document, document_id)
            if document is None or document.status == "deleting":
                raise NotFoundError("Document not found")
            job = self._new_job(session, document)
            session.commit()
            job_id = job.id
        self._orchestrator.runner.enqueue(job_id)
        return self.get(document_id)

    @staticmethod
    def _new_job(session: Session, document: Document) -> IngestionJob:
        previous = session.scalar(
            select(IngestionJob)
            .where(IngestionJob.document_id == document.id)
            .order_by(IngestionJob.created_at.desc())
            .limit(1)
        )
        document.status = "queued"
        document.error_code = document.error_message = None
        job = IngestionJob(
            document_id=document.id,
            filename=document.original_filename,
            status="queued",
            retry_count=(previous.retry_count + 1) if previous else 0,
        )
        session.add(job)
        session.flush()
        return job

    def delete(self, document_id: str) -> None:
        """Remove the document from SQLite, FTS5, FAISS and disk."""
        with self._sessions() as session:
            document = session.get(Document, document_id)
            if document is None:
                raise NotFoundError("Document not found")
            relative_path = document.stored_relative_path
            # Marking first stops in-flight indexing from re-adding rows for this document.
            document.status = "deleting"
            session.commit()
            vector_ids = self._index.purge_document_vectors(session, document_id)
            self._index.purge_fts(session, document_id)
            session.query(IngestionJob).filter_by(document_id=document_id).update(
                {"document_id": None}
            )
            session.delete(document)
            session.commit()
        self._index.remove_vectors(vector_ids)
        self._files.delete(relative_path)
        log.info("Deleted document %s (%d vectors)", document_id, len(vector_ids))

    def bulk_delete(self, ids: list[str]) -> int:
        deleted = 0
        for document_id in ids:
            try:
                self.delete(document_id)
            except NotFoundError:
                continue
            deleted += 1
        return deleted

    def rebuild_all(self) -> int:
        """Start a new index version for the configured embedding model; re-queue every file."""
        self._index.begin_rebuild(self._settings.embedding_model_id)
        with self._sessions() as session:
            documents = list(session.scalars(select(Document).where(Document.status != "deleting")))
            job_ids = [self._new_job(session, document).id for document in documents]
            session.commit()
        for job_id in job_ids:
            self._orchestrator.runner.enqueue(job_id)
        log.info("Queued full re-index of %d documents", len(job_ids))
        return len(job_ids)
