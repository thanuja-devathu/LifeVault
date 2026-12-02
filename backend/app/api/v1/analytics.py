"""Analytics overview endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import ContainerDep
from app.schemas.dashboard import AnalyticsOverview

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/overview", response_model=AnalyticsOverview)
def overview(container: ContainerDep) -> AnalyticsOverview:
    return container.dashboard.analytics()
