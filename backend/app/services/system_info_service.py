"""Static and filesystem information for Settings → Storage and Settings → About."""

from __future__ import annotations

import platform
import shutil
import sqlite3
import sys

from app.core.config import Settings
from app.schemas.system import AboutInfo, LicenseInfo, StorageInfo
from app.services.settings_service import SettingsService
from app.services.storage_usage import StorageUsage

BACKUP_GUIDANCE = (
    "Stop LifeVault (or use scripts/backup.sh, which uses the SQLite backup API), then copy the "
    "whole data directory: lifevault.db, uploads/, and index/. The FAISS index is rebuildable "
    "from the database, but backing it up avoids a rebuild. Restore with scripts/restore.sh. "
    "Data is stored locally and is not encrypted at rest."
)

THIRD_PARTY_LICENSES: list[tuple[str, str, str]] = [
    ("FastAPI", "MIT", "https://github.com/fastapi/fastapi"),
    ("SQLAlchemy", "MIT", "https://www.sqlalchemy.org"),
    ("PyMuPDF", "AGPL-3.0 / commercial", "https://github.com/pymupdf/PyMuPDF"),
    ("python-docx", "MIT", "https://github.com/python-openxml/python-docx"),
    ("openpyxl", "MIT", "https://openpyxl.readthedocs.io"),
    ("Tesseract OCR", "Apache-2.0", "https://github.com/tesseract-ocr/tesseract"),
    ("FAISS", "MIT", "https://github.com/facebookresearch/faiss"),
    ("sentence-transformers", "Apache-2.0", "https://www.sbert.net"),
    ("Ollama", "MIT", "https://github.com/ollama/ollama"),
    ("React", "MIT", "https://react.dev"),
    ("Embedding models", "Per model card on Hugging Face", "https://huggingface.co"),
]


class SystemInfoService:
    """Reports disk usage, logging configuration and version/licence details."""

    def __init__(
        self,
        env: Settings,
        settings: SettingsService,
        usage: StorageUsage,
    ) -> None:
        self._env = env
        self._settings = settings
        self._usage = usage

    def storage_info(self) -> StorageInfo:
        usage = self._usage.breakdown()
        return StorageInfo(
            data_dir=str(self._env.data_dir),
            uploads_bytes=usage.uploads,
            database_bytes=usage.database,
            index_bytes=usage.index,
            models_bytes=usage.models,
            logs_bytes=usage.logs,
            total_bytes=usage.total,
            storage_budget_bytes=self._usage.budget_bytes(usage.total),
            disk_free_bytes=shutil.disk_usage(self._env.data_dir).free,
            log_dir=str(self._env.log_dir),
            log_file=self._env.log_file,
            log_level=self._env.log_level,
            log_max_bytes=self._env.log_max_bytes,
            log_backup_count=self._env.log_max_backup_files,
            backup_guidance=BACKUP_GUIDANCE,
        )

    def about(self) -> AboutInfo:
        return AboutInfo(
            app_name=self._env.app_name,
            version=self._env.app_version,
            python_version=sys.version.split()[0],
            platform=f"{platform.system()} {platform.release()} ({platform.machine()})",
            sqlite_version=sqlite3.sqlite_version,
            embedding_model_id=self._settings.embedding_model_id,
            ollama_base_url=self._env.ollama_base_url,
            ollama_model=self._env.ollama_model,
            licenses=[
                LicenseInfo(name=name, license=license_name, url=url)
                for name, license_name, url in THIRD_PARTY_LICENSES
            ],
        )
