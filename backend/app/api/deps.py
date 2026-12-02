"""Route dependencies and small helpers shared by v1 routers."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from app.core.dependencies import Container
from app.retrieval.filters import SearchFilters
from app.schemas.search import FiltersIn


def get_container(request: Request) -> Container:
    container: Container = request.app.state.container
    return container


ContainerDep = Annotated[Container, Depends(get_container)]


def to_filters(filters: FiltersIn) -> SearchFilters:
    return SearchFilters(
        file_types=[extension.lower().lstrip(".") for extension in filters.file_types],
        modified_after=filters.modified_after,
        modified_before=filters.modified_before,
        collection_id=filters.collection_id,
    )
