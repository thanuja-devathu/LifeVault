"""Health endpoints. ``/health`` never depends on Ollama; dependency state is reported separately."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter

from app.api.deps import ContainerDep
from app.schemas.system import DependencyHealth, HealthOut

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthOut)
def health(container: ContainerDep) -> HealthOut:
    database_ok = container.health.database_ok()
    return HealthOut(
        status="ok" if database_ok else "starting",
        database=database_ok,
        version=container.env.app_version,
        time=datetime.now(UTC),
    )


@router.get("/health/dependencies", response_model=DependencyHealth)
def dependencies(container: ContainerDep) -> DependencyHealth:
    return container.health.dependencies()
