"""Ingestion orchestrator: validate -> extract -> chunk -> embed -> persist, with job state.

Each stage updates the document status and job record so the UI shows real progress. Failures are
recorded on the job and document; one failing file never stops the worker or other files.
"""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import SearchNotReady
from app.core.logging import get_logger
from app.database.base import utcnow
from app.database.models import Document, IngestionJob
from app.ingestion.chunking.chunker import Chunk, chunk_sections
from app.ingestion.embeddings.hf_embedder import EmbedderProvider
from app.ingestion.extractors.base import ExtractionError, ExtractionOptions, ExtractionResult
from app.ingestion.extractors.image_extractor import ImageExtractor
from app.ingestion.extractors.registry import get_extractor, read_header, signature_matches
from app.ingestion.image_description import ImageDescriber
from app.ingestion.jobs.runner import JobRunner
from app.ingestion.persistence import DocumentIndexWriter, StagedDocument
from app.services.index_service import IndexService
from app.services.settings_service import SettingsService
from app.storage.file_store import FileStore

log = get_logger("ingestion")

ACTIVE_JOB_STATUSES = ("queued", "running")
FINISHED_DOCUMENT_STATUSES = ("indexed", "failed", "deleting")
UNEXPECTED_ERROR_MESSAGE = (
    "Unexpected error while indexing this file; see the server log for details"
)


def _elapsed_ms(start: float) -> float:
    return (time.perf_counter() - start) * 1000


def embedding_text(filename: str, chunk: Chunk) -> str:
    """Text sent to the embedder: file title and section context make short chunks findable."""
    title = Path(filename).stem.replace("_", " ").replace("-", " ")
    heading = chunk.locator.heading
    if heading and heading.startswith("Page "):
        heading = None
    parts = [title, heading or chunk.locator.sheet_name or "", chunk.text]
    return "\n".join(part for part in parts if part)


class IngestionOrchestrator:
    """Runs the per-document pipeline (validate, extract, chunk, embed, index) for queued jobs.

    Job and document status are updated after each stage in SQLite. Pipeline failures are
    recorded on the job and document rather than raised, so one bad file never stops a worker.
    Work executes on the ``runner`` thread pool; ``recover`` re-queues jobs interrupted by a restart.
    """

    def __init__(
        self,
        env: Settings,
        session_factory: sessionmaker[Session],
        file_store: FileStore,
        index: IndexService,
        provider: EmbedderProvider,
        settings: SettingsService,
    ) -> None:
        self._env = env
        self._sessions = session_factory
        self._files = file_store
        self._index = index
        self._provider = provider
        self._settings = settings
        self._image_extractor = ImageExtractor(ImageDescriber(env))
        self._writer = DocumentIndexWriter(session_factory, index)
        self.runner = JobRunner(int(settings.get("indexing", "ingestion_workers")), self.process)

    # ---- lifecycle ------------------------------------------------------------------------------
    def recover(self) -> int:
        """Re-queue jobs interrupted by a restart (jobs stop when the process exits)."""
        with self._sessions() as session:
            jobs = list(
                session.scalars(
                    select(IngestionJob).where(IngestionJob.status.in_(ACTIVE_JOB_STATUSES))
                )
            )
            for job in jobs:
                job.status = "queued"
                document = session.get(Document, job.document_id) if job.document_id else None
                if document and document.status not in FINISHED_DOCUMENT_STATUSES:
                    document.status = "queued"
            session.commit()
            job_ids = [job.id for job in jobs]
        if self._settings.get("general", "auto_index"):
            for job_id in job_ids:
                self.runner.enqueue(job_id)
        log.info("Recovered %d interrupted ingestion jobs", len(job_ids))
        return len(job_ids)

    def shutdown(self) -> None:
        self.runner.shutdown()

    # ---- job processing -------------------------------------------------------------------------
    def process(self, job_id: str) -> None:
        """Run one job to completion; failures are stored on the job and document, not raised."""
        document_id = self._mark_running(job_id)
        if document_id is None:
            return
        started = time.perf_counter()
        try:
            self._run_pipeline(job_id, document_id)
        except ExtractionError as exc:
            log.warning("Job %s failed (%s): %s", job_id, exc.code, exc.__cause__ or exc.message)
            self._fail(job_id, document_id, exc.code, exc.message)
        except SearchNotReady:
            log.exception("Embedding model unavailable for ingestion job %s", job_id)
            self._fail(
                job_id,
                document_id,
                SearchNotReady.code,
                "Embedding model unavailable or could not be loaded. Check Settings > Indexing, "
                "download the configured model with .venv/bin/python scripts/download_models.py "
                "<model-id>, then retry indexing.",
            )
        except Exception:  # pipeline boundary: record, log with traceback, keep worker alive
            log.exception("Ingestion failed for job %s", job_id)
            self._fail(job_id, document_id, "INDEXING_FAILED", UNEXPECTED_ERROR_MESSAGE)
        else:
            log.info("Job %s completed in %.0f ms", job_id, _elapsed_ms(started))

    def _mark_running(self, job_id: str) -> str | None:
        with self._sessions() as session:
            job = session.get(IngestionJob, job_id)
            if job is None or job.document_id is None:
                return None
            job.status = "running"
            job.started_at = utcnow()
            job.error_code = job.error_message = None
            session.commit()
            return job.document_id

    def _run_pipeline(self, job_id: str, document_id: str) -> None:
        with self._sessions() as session:
            document = session.get(Document, document_id)
            if document is None or document.status == "deleting":
                return
            path = self._files.resolve(document.stored_relative_path)
            extension, filename = document.extension, document.original_filename
        metrics: dict[str, float] = {}

        self._stage(job_id, document_id, "validating")
        self._validate_file(path, extension)

        self._stage(job_id, document_id, "extracting")
        started = time.perf_counter()
        extractor = get_extractor(extension, image_extractor=self._image_extractor)
        extraction = extractor.extract(path, self._extraction_options())
        metrics["extract_ms"] = _elapsed_ms(started)
        if extraction.total_chars == 0:
            raise ExtractionError("NO_TEXT_EXTRACTED", "No text could be extracted from this file")

        self._stage(job_id, document_id, "chunking")
        started = time.perf_counter()
        chunks = self._chunk(extraction)
        metrics["chunk_ms"] = _elapsed_ms(started)
        metrics["chunks"] = float(len(chunks))

        self._stage(job_id, document_id, "embedding")
        started = time.perf_counter()
        model_id = self._settings.embedding_model_id
        vectors = self._embed(model_id, filename, chunks)
        metrics["embed_ms"] = _elapsed_ms(started)

        self._stage(job_id, document_id, "indexing")
        started = time.perf_counter()
        self._writer.write(document_id, StagedDocument(extraction, chunks, vectors), model_id)
        metrics["index_ms"] = _elapsed_ms(started)
        self._complete(job_id, document_id, metrics)

    # ---- pipeline steps -------------------------------------------------------------------------
    @staticmethod
    def _validate_file(path: Path, extension: str) -> None:
        if not path.exists():
            raise ExtractionError("FILE_MISSING", "The stored file is missing")
        if not signature_matches(extension, read_header(path)):
            raise ExtractionError("SIGNATURE_MISMATCH", "File content does not match its extension")

    def _extraction_options(self) -> ExtractionOptions:
        return ExtractionOptions(
            ocr_enabled=bool(self._settings.get("indexing", "ocr_enabled")),
            ocr_languages=str(self._settings.get("indexing", "ocr_languages")),
            max_spreadsheet_rows=self._env.max_spreadsheet_rows,
            max_pdf_pages=self._env.max_pdf_pages,
            max_extracted_chars=self._env.max_extracted_chars,
        )

    def _chunk(self, extraction: ExtractionResult) -> list[Chunk]:
        chunks = chunk_sections(
            extraction.sections,
            self._settings.chunk_target_tokens,
            self._settings.chunk_overlap_tokens,
        )
        if not chunks:
            raise ExtractionError("NO_TEXT_EXTRACTED", "No indexable text was produced")
        return chunks

    def _embed(self, model_id: str, filename: str, chunks: list[Chunk]) -> np.ndarray:
        embedder = self._provider.get(model_id)
        vectors = embedder.encode_documents(
            [embedding_text(filename, chunk) for chunk in chunks],
            batch_size=int(self._settings.get("indexing", "embedding_batch_size")),
        )
        try:
            self._index.bind_model(embedder.info())
        except ValueError as exc:
            raise ExtractionError(
                "EMBEDDING_MODEL_MISMATCH", "Embedding model changed; run a full re-index"
            ) from exc
        return vectors

    # ---- job/document state ---------------------------------------------------------------------
    def _stage(self, job_id: str, document_id: str, stage: str) -> None:
        with self._sessions() as session:
            job = session.get(IngestionJob, job_id)
            document = session.get(Document, document_id)
            if job:
                job.current_stage = stage
            if document and document.status != "deleting":
                document.status = stage
            session.commit()

    def _complete(self, job_id: str, document_id: str, metrics: dict[str, float]) -> None:
        now = utcnow()
        with self._sessions() as session:
            job = session.get(IngestionJob, job_id)
            document = session.get(Document, document_id)
            if document and document.status != "deleting":
                document.status = "indexed"
                document.indexed_at = now
                document.error_code = document.error_message = None
            if job:
                job.status = "completed"
                job.current_stage = "indexed"
                job.completed_at = now
                job.progress_value = 1.0
                job.metrics_json = {name: round(value, 2) for name, value in metrics.items()}
            session.commit()
        log.info(
            "Indexed document %s: %s",
            document_id,
            {metric_name: round(metric_value, 1) for metric_name, metric_value in metrics.items()},
        )

    def _fail(self, job_id: str, document_id: str, code: str, message: str) -> None:
        with self._sessions() as session:
            job = session.get(IngestionJob, job_id)
            document = session.get(Document, document_id)
            if document and document.status != "deleting":
                document.status = "failed"
                document.error_code = code
                document.error_message = message
            if job:
                job.status = "failed"
                job.error_code = code
                job.error_message = message
                job.completed_at = utcnow()
            session.commit()
        if code == "DOCUMENT_DELETED":
            log.info("Job %s stopped: the document was deleted while indexing", job_id)
        else:
            log.warning("Job %s failed: %s", job_id, code)
