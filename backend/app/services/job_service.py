"""Read access to ingestion jobs."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import NotFoundError
from app.database.models import IngestionJob
from app.schemas.documents import JobOut


def job_out(job: IngestionJob) -> JobOut:
    # model_validate checks the stored status/stage strings against the API literals.
    return JobOut.model_validate(
        {
            "id": job.id,
            "document_id": job.document_id,
            "filename": job.filename,
            "status": job.status,
            "current_stage": job.current_stage,
            "progress_value": job.progress_value,
            "started_at": job.started_at,
            "completed_at": job.completed_at,
            "error_code": job.error_code,
            "error_message": job.error_message,
            "retry_count": job.retry_count,
            "metrics": {
                metric_name: float(metric_value)
                for metric_name, metric_value in (job.metrics_json or {}).items()
            },
        }
    )


class JobService:
    """Read-only access to ingestion jobs as API output models."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sessions = session_factory

    def list(self, ids: list[str] | None, limit: int) -> list[JobOut]:
        statement = select(IngestionJob).order_by(IngestionJob.created_at.desc())
        if ids:
            statement = statement.where(IngestionJob.id.in_(ids))
        with self._sessions() as session:
            return [job_out(j) for j in session.scalars(statement.limit(limit))]

    def get(self, job_id: str) -> JobOut:
        with self._sessions() as session:
            job = session.get(IngestionJob, job_id)
            if job is None:
                raise NotFoundError("Job not found")
            return job_out(job)
