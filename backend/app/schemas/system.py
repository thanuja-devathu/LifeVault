"""Health, settings, storage and About schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from app.schemas.common import ApiModel


class SettingsPatchResponse(ApiModel):
    """Settings after a patch; ``reindex_required`` is true if existing files must be re-indexed."""

    settings: dict[str, dict[str, Any]]
    reindex_required: bool
    warnings: list[str]


class ComponentStatus(ApiModel):
    """Health of one dependency; ``disabled`` means intentionally off rather than failing."""

    status: Literal["ok", "error", "disabled"]
    detail: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class DependencyHealth(ApiModel):
    """Per-component health; ``qa_ready`` additionally requires a reachable Ollama."""

    search_ready: bool
    qa_ready: bool
    components: dict[str, ComponentStatus]


class HealthOut(ApiModel):
    """Liveness check; ``starting`` means the database is not yet reachable."""

    status: Literal["ok", "starting"]
    database: bool
    version: str
    time: datetime


class StorageInfo(ApiModel):
    """Disk usage by category and logging configuration; all sizes are in bytes."""

    data_dir: str
    uploads_bytes: int
    database_bytes: int
    index_bytes: int
    models_bytes: int
    logs_bytes: int
    total_bytes: int
    storage_budget_bytes: int | None
    disk_free_bytes: int
    log_dir: str
    log_file: str
    log_level: str
    log_max_bytes: int
    log_backup_count: int
    backup_guidance: str


class LicenseInfo(ApiModel):
    """A third-party component and its license."""

    name: str
    license: str
    url: str | None = None


class AboutInfo(ApiModel):
    """Application, runtime and model configuration shown on the About page."""

    app_name: str
    version: str
    python_version: str
    platform: str
    sqlite_version: str
    embedding_model_id: str
    ollama_base_url: str
    ollama_model: str
    licenses: list[LicenseInfo]
