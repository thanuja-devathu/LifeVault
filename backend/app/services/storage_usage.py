"""Disk-usage accounting shared by the dashboard and the Settings → Storage page."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from app.core.config import Settings
from app.services.settings_service import SettingsService
from app.storage.file_store import FileStore, directory_size

BYTES_PER_MB = 1024 * 1024


@dataclass(frozen=True)
class StorageBreakdown:
    uploads: int
    database: int
    index: int
    models: int
    logs: int

    @property
    def total(self) -> int:
        return self.uploads + self.database + self.index + self.models + self.logs


class StorageUsage:
    """Computes the storage categories reported throughout LifeVault."""

    def __init__(self, env: Settings, files: FileStore, settings: SettingsService) -> None:
        self._env = env
        self._files = files
        self._settings = settings

    def database_files(self) -> list[Path]:
        """The SQLite file plus its WAL/shared-memory companions (empty for non-file URLs)."""
        path = self._env.database_path
        if path is None:
            return []
        return [path, path.with_name(f"{path.name}-wal"), path.with_name(f"{path.name}-shm")]

    def database_bytes(self) -> int:
        return sum(
            database_file.stat().st_size
            for database_file in self.database_files()
            if database_file.exists()
        )

    def breakdown(self) -> StorageBreakdown:
        return StorageBreakdown(
            uploads=self._files.total_bytes(),
            database=self.database_bytes(),
            index=directory_size(self._env.faiss_dir),
            models=directory_size(self._env.model_cache_dir),
            logs=directory_size(self._env.log_dir),
        )

    def used_bytes(self) -> int:
        return self.breakdown().total

    def budget_bytes(self, used_bytes: int) -> int | None:
        """Soft budget: -1 uses current usage plus disk free space; 0 disables it."""
        megabytes = int(self._settings.get("storage", "storage_budget_mb"))
        if megabytes == -1:
            return used_bytes + shutil.disk_usage(self._env.data_dir).free
        return megabytes * BYTES_PER_MB if megabytes > 0 else None
