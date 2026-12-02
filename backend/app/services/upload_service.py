"""Upload handling: validation, SHA-256 duplicate detection and registration of new documents."""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from typing import BinaryIO

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import AppError, NotFoundError, UnsupportedFileType, ValidationFailed
from app.core.logging import get_logger
from app.database.base import new_id, utcnow
from app.database.models import Collection, Document, IngestionJob, document_collections
from app.database.repositories.documents import DocumentRepository
from app.ingestion.extractors.registry import MIME_TYPES, read_header, signature_matches
from app.ingestion.orchestrator import IngestionOrchestrator
from app.schemas.common import ErrorBody
from app.schemas.documents import DuplicateRef, UploadItem
from app.services.document_service import DocumentService
from app.services.settings_service import SettingsService
from app.storage.file_store import FileStore, StagedFile

log = get_logger("upload")

MAX_DISPLAY_NAME_LENGTH = 255
_UNSAFE_NAME_CHARS = re.compile(r"[\x00-\x1f\x7f\\/]")


@dataclass
class IncomingFile:
    """An uploaded file as received: the client-supplied filename and a readable binary stream."""

    filename: str
    stream: BinaryIO


def safe_display_name(filename: str) -> str:
    """Strip any directory part and control characters from a user-supplied filename."""
    base = filename.replace("\\", "/").split("/")[-1]
    name = _UNSAFE_NAME_CHARS.sub("_", base).strip().strip(".")
    return (name or "file")[:MAX_DISPLAY_NAME_LENGTH]


def extension_of(filename: str) -> str:
    return filename.rsplit(".", 1)[-1].lower() if "." in filename else ""


class UploadService:
    """Accepts files one by one so a single bad file never fails the whole batch."""

    def __init__(
        self,
        env: Settings,
        session_factory: sessionmaker[Session],
        files: FileStore,
        orchestrator: IngestionOrchestrator,
        documents: DocumentService,
        settings: SettingsService,
    ) -> None:
        self._env = env
        self._sessions = session_factory
        self._files = files
        self._orchestrator = orchestrator
        self._documents = documents
        self._settings = settings
        self._registration_lock = threading.Lock()

    def upload(
        self, incoming: list[IncomingFile], duplicate_policy: str, collection_id: str | None
    ) -> list[UploadItem]:
        if collection_id:
            with self._sessions() as session:
                if session.get(Collection, collection_id) is None:
                    raise NotFoundError("Collection not found")
        return [
            self._upload_one(incoming_file, duplicate_policy, collection_id)
            for incoming_file in incoming
        ]

    def _upload_one(
        self, incoming: IncomingFile, duplicate_policy: str, collection_id: str | None
    ) -> UploadItem:
        display = safe_display_name(incoming.filename)
        try:
            return self._accept(display, incoming.stream, duplicate_policy, collection_id)
        except AppError as exc:
            log.info("Upload rejected (%s)", exc.code)
            return UploadItem(
                filename=display,
                outcome="rejected",
                error=ErrorBody(code=exc.code, message=exc.message),
            )

    def _accept(
        self, display: str, stream: BinaryIO, policy: str, collection_id: str | None
    ) -> UploadItem:
        extension = self._validated_extension(display)
        staged = self._files.stage(stream, self._settings.max_upload_bytes)
        try:
            self._validate_content(staged, extension)
            # Hashing/copying above is slow and runs in parallel; the duplicate check and the
            # registration below must be atomic or identical simultaneous uploads all get accepted.
            with self._registration_lock:
                return self._register_unless_duplicate(
                    display, extension, staged, policy, collection_id
                )
        finally:
            self._files.discard(staged)  # no-op once the file was moved into permanent storage

    def _register_unless_duplicate(
        self,
        display: str,
        extension: str,
        staged: StagedFile,
        policy: str,
        collection_id: str | None,
    ) -> UploadItem:
        existing = self._find_duplicate(staged.sha256)
        if existing is not None and policy == "skip":
            return UploadItem(filename=display, outcome="duplicate", duplicate_of=existing)
        if existing is not None:
            self._documents.delete(existing.id)
        document_id = new_id()
        relative_path = self._files.commit(staged, document_id, extension)
        try:
            return self._register(
                document_id, display, extension, relative_path, staged, collection_id
            )
        except Exception:
            # Never leave an orphaned original behind if the database write fails.
            self._files.delete(relative_path)
            raise

    def _validated_extension(self, display: str) -> str:
        extension = extension_of(display)
        allowed = self._env.allowed_extension_set
        if extension not in allowed or extension not in MIME_TYPES:
            kind = f"'.{extension}' files are" if extension else "Files without an extension are"
            raise UnsupportedFileType(
                f"{kind} not supported. Allowed: {', '.join(sorted(allowed))}"
            )
        return extension

    @staticmethod
    def _validate_content(staged: StagedFile, extension: str) -> None:
        if staged.size_bytes == 0:
            raise ValidationFailed("File is empty")
        if not signature_matches(extension, read_header(staged.temp_path)):
            raise UnsupportedFileType("File content does not match its extension")

    def _find_duplicate(self, sha256: str) -> DuplicateRef | None:
        with self._sessions() as session:
            existing = DocumentRepository(session).find_by_hash(sha256)
            if existing is None:
                return None
            return DuplicateRef(id=existing.id, original_filename=existing.original_filename)

    def _register(
        self,
        document_id: str,
        display: str,
        extension: str,
        relative_path: str,
        staged: StagedFile,
        collection_id: str | None,
    ) -> UploadItem:
        now = utcnow()
        with self._sessions() as session:
            document = Document(
                id=document_id,
                original_filename=display,
                stored_relative_path=relative_path,
                extension=extension,
                mime_type=MIME_TYPES[extension],
                file_size_bytes=staged.size_bytes,
                sha256=staged.sha256,
                created_at=now,
                modified_at=now,
                status="queued",
            )
            job = IngestionJob(document_id=document_id, filename=display, status="queued")
            session.add_all([document, job])
            session.flush()
            if collection_id:
                session.execute(
                    document_collections.insert().values(
                        document_id=document_id, collection_id=collection_id
                    )
                )
            session.commit()
            job_id = job.id
            dto = DocumentRepository(session).to_out_one(document)
        log.info(
            "Accepted upload: document=%s type=%s size=%d",
            document_id,
            extension,
            staged.size_bytes,
        )
        if self._settings.get("general", "auto_index"):
            self._orchestrator.runner.enqueue(job_id)
        return UploadItem(filename=display, outcome="accepted", document=dto, job_id=job_id)
