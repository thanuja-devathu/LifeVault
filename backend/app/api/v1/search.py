"""File search endpoint and search-history management."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import ContainerDep, to_filters
from app.schemas.search import HistoryResponse, SearchRequest, SearchResponse

router = APIRouter(prefix="/search", tags=["search"])


@router.post("", response_model=SearchResponse)
def search(container: ContainerDep, body: SearchRequest) -> SearchResponse:
    mode = body.mode or container.settings.get("general", "default_search_mode")
    limit = body.limit or int(container.settings.get("general", "default_result_limit"))
    response = container.file_search.search(
        body.query, mode, to_filters(body.filters), limit, body.offset, body.sort
    )
    if body.offset == 0:
        container.search_history.remember(body.query)
    return response


@router.get("/history", response_model=HistoryResponse)
def history(
    container: ContainerDep, limit: Annotated[int, Query(ge=1, le=50)] = 10
) -> HistoryResponse:
    return HistoryResponse(items=container.search_history.recent(limit))


@router.delete("/history", status_code=204)
def clear_history(container: ContainerDep) -> Response:
    container.search_history.clear()
    return Response(status_code=204)
