"""Ingestion job status endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import ContainerDep
from app.schemas.documents import JobList, JobOut

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("", response_model=JobList)
def list_jobs(
    container: ContainerDep,
    ids: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
) -> JobList:
    wanted = [i for i in (ids or "").split(",") if i]
    return JobList(items=container.jobs.list(wanted or None, limit))


@router.get("/{job_id}", response_model=JobOut)
def get_job(container: ContainerDep, job_id: str) -> JobOut:
    return container.jobs.get(job_id)
