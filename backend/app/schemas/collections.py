"""Collection CRUD schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import Field, StringConstraints

from app.schemas.common import ApiModel

CollectionName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


class CollectionOut(ApiModel):
    """A collection with its current document count."""

    id: str
    name: str
    description: str | None
    file_count: int
    created_at: datetime
    updated_at: datetime


class CollectionList(ApiModel):
    """All collections."""

    items: list[CollectionOut]


class CollectionCreate(ApiModel):
    """Request to create a collection; names must be unique ignoring case (409 otherwise)."""

    name: CollectionName
    description: str | None = Field(default=None, max_length=2000)


class CollectionPatch(ApiModel):
    """Partial update of a collection's name and/or description."""

    name: CollectionName | None = None
    description: str | None = Field(default=None, max_length=2000)


class AssignDocuments(ApiModel):
    """Documents to add to a collection."""

    document_ids: list[str] = Field(min_length=1, max_length=1000)
