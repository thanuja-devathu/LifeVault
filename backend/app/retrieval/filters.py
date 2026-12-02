"""Explicit user filters translated into parameterised SQL conditions on ``documents``."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class SearchFilters:
    """User-selected constraints on candidate documents; unset fields apply no restriction.

    ``file_types`` are extensions, ``modified_*`` bound ``Document.modified_at`` inclusively.
    """

    file_types: list[str] = field(default_factory=list)
    modified_after: datetime | None = None
    modified_before: datetime | None = None
    collection_id: str | None = None
    document_id: str | None = None  # internal: restrict to a single document

    def to_dict(self) -> dict[str, Any]:
        return {
            "file_types": self.file_types,
            "modified_after": self.modified_after.isoformat() if self.modified_after else None,
            "modified_before": self.modified_before.isoformat() if self.modified_before else None,
            "collection_id": self.collection_id,
        }


def build_document_conditions(
    filters: SearchFilters, *, alias: str = "d", skip_file_types: bool = False
) -> tuple[list[str], dict[str, Any]]:
    """Return SQL conditions (always including the searchable-only rule) and bound parameters.

    A file is searchable once indexed, and stays searchable while it is being re-indexed because
    the old chunks are only swapped out atomically when the new ones are ready.
    """
    clauses = [
        f"({alias}.status = 'indexed' OR "
        f"({alias}.status NOT IN ('failed', 'deleting') AND {alias}.indexed_at IS NOT NULL))"
    ]
    params: dict[str, Any] = {}
    if filters.file_types and not skip_file_types:
        keys = []
        for i, extension in enumerate(filters.file_types):
            key = f"ft{i}"
            params[key] = extension.lower().lstrip(".")
            keys.append(f":{key}")
        clauses.append(f"{alias}.extension IN ({', '.join(keys)})")
    if filters.modified_after:
        clauses.append(f"{alias}.modified_at >= :modified_after")
        params["modified_after"] = _naive_utc(filters.modified_after)
    if filters.modified_before:
        clauses.append(f"{alias}.modified_at <= :modified_before")
        params["modified_before"] = _naive_utc(filters.modified_before)
    if filters.collection_id:
        clauses.append(
            f"{alias}.id IN (SELECT document_id FROM document_collections "
            "WHERE collection_id = :collection_id)"
        )
        params["collection_id"] = filters.collection_id
    if filters.document_id:
        clauses.append(f"{alias}.id = :document_id")
        params["document_id"] = filters.document_id
    return clauses, params


def _naive_utc(value: datetime) -> datetime:
    from datetime import UTC

    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)
