"""Application configuration: validated settings from the single root ``config.env`` file.

Variables already present in the process environment override the file (useful for secrets).
"""

from __future__ import annotations

import os
import re
import sys
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]
CONFIG_FILE = PROJECT_ROOT / "config.env"
_SIZE_PATTERN = re.compile(r"^\s*(\d+)\s*(B|KB|MB|GB)?\s*$", re.IGNORECASE)
_SIZE_UNITS = {"B": 1, "KB": 1024, "MB": 1024**2, "GB": 1024**3}


class ConfigurationError(Exception):
    """The configuration file or environment holds a missing or invalid value."""


def parse_size(text: str) -> int:
    """Parse ``10MB``, ``512KB`` or a plain byte count into bytes."""
    match = _SIZE_PATTERN.match(text)
    if match is None:
        raise ValueError("Invalid size; use a number of bytes or e.g. 10MB, 512KB")
    return int(match.group(1)) * _SIZE_UNITS[(match.group(2) or "B").upper()]


def _resolve(path: str | Path) -> Path:
    resolved_path = Path(path).expanduser()
    return (
        resolved_path if resolved_path.is_absolute() else (PROJECT_ROOT / resolved_path).resolve()
    )


class Settings(BaseSettings):
    """Machine-specific settings. Runtime-editable values are layered on top via the DB."""

    model_config = SettingsConfigDict(
        env_file=CONFIG_FILE, env_file_encoding="utf-8", extra="ignore"
    )

    # Application
    app_env: Literal["development", "production", "test"] = "development"
    app_name: str = "LifeVault"
    app_version: str = "0.1.0"
    app_host: str = "127.0.0.1"
    app_port: int = Field(8000, ge=1, le=65535)
    frontend_host: str = "127.0.0.1"
    frontend_port: int = Field(5173, ge=1, le=65535)
    api_prefix: str = "/api/v1"
    cors_origins: str = ""

    # Paths
    data_dir: Path = Path("./data")
    upload_dir: Path = Path("./data/uploads")
    database_url: str = "sqlite:///./data/lifevault.db"
    database_auto_migrate: bool = True
    faiss_dir: Path = Path("./data/index")
    model_cache_dir: Path = Path("./data/models")
    log_dir: Path = Path("./data/logs")
    temp_dir: Path = Path("./data/tmp")

    # Upload and ingestion
    max_upload_mb: int = Field(50, ge=1, le=2048)
    allowed_extensions: str = "pdf,docx,txt,png,jpg,jpeg,csv,xlsx"
    ocr_enabled: bool = True
    ocr_languages: str = "eng"
    ingestion_workers: int = Field(1, ge=1, le=16)
    embedding_batch_size: int = Field(32, ge=1, le=512)
    chunk_target_tokens: int = Field(500, ge=50, le=2000)
    chunk_overlap_tokens: int = Field(75, ge=0, le=500)
    max_spreadsheet_rows: int = Field(50_000, ge=100)
    max_pdf_pages: int = Field(2_000, ge=1)
    max_extracted_chars: int = Field(20_000_000, ge=1000)
    torch_num_threads: int = Field(8, ge=1, le=256)
    storage_budget_mb: int = Field(2048, ge=-1)

    # Hugging Face
    hf_token: str = ""
    hf_home: Path = Path("./data/models/huggingface")
    hf_embedding_model_id: str = "sentence-transformers/all-MiniLM-L6-v2"
    hf_embedding_revision: str = "main"
    hf_reranker_enabled: bool = False
    hf_reranker_model_id: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    hf_local_files_only: bool = False
    hf_hub_offline: bool = False
    transformers_offline: bool = False

    # Retrieval
    default_search_mode: Literal["keyword", "semantic", "hybrid", "hybrid_rerank"] = "hybrid"
    keyword_top_k: int = Field(20, ge=1, le=500)
    semantic_top_k: int = Field(20, ge=1, le=500)
    semantic_min_score: float = Field(0.15, ge=-1.0, le=1.0)
    rrf_k: int = Field(60, ge=1, le=1000)
    rerank_top_k: int = Field(10, ge=1, le=100)
    default_result_limit: int = Field(10, ge=1, le=50)
    faiss_index_type: Literal["IndexFlatIP"] = "IndexFlatIP"

    # Ollama
    ollama_enabled: bool = True
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2:3b"
    ollama_vision_model: str = "qwen3-vl:32b"
    ollama_request_timeout_seconds: int = Field(120, ge=5)
    ollama_context_window: int = Field(8192, ge=512)
    qa_top_k: int = Field(8, ge=1, le=30)
    qa_max_context_tokens: int = Field(6000, ge=200)

    # Logging
    log_level: Literal["DEBUG", "INFO", "WARN", "ERROR"] = "INFO"
    log_max_file_size: str = "10MB"
    log_max_backup_files: int = Field(5, ge=0, le=100)
    log_file: str = "lifevault.log"

    @field_validator("api_prefix")
    @classmethod
    def _prefix(cls, value: str) -> str:
        return "/" + value.strip("/") if value.strip("/") else ""

    @field_validator("log_level", mode="before")
    @classmethod
    def _log_level(cls, value: object) -> object:
        level = str(value).strip().upper()
        return "WARN" if level == "WARNING" else level

    @field_validator("log_max_file_size")
    @classmethod
    def _log_size(cls, value: str) -> str:
        if parse_size(value) < 1024:
            raise ValueError("LOG_MAX_FILE_SIZE must be at least 1KB")
        return value

    @field_validator("allowed_extensions")
    @classmethod
    def _extensions(cls, raw_extensions: str) -> str:
        exts = [
            extension.strip().lower().lstrip(".")
            for extension in raw_extensions.split(",")
            if extension.strip()
        ]
        if not exts:
            raise ValueError("ALLOWED_EXTENSIONS must not be empty")
        return ",".join(exts)

    @model_validator(mode="after")
    def _check(self) -> Settings:
        if self.chunk_overlap_tokens >= self.chunk_target_tokens:
            raise ValueError("CHUNK_OVERLAP_TOKENS must be smaller than CHUNK_TARGET_TOKENS")
        self.data_dir = _resolve(self.data_dir)
        self.upload_dir = _resolve(self.upload_dir)
        self.faiss_dir = _resolve(self.faiss_dir)
        self.model_cache_dir = _resolve(self.model_cache_dir)
        self.log_dir = _resolve(self.log_dir)
        self.temp_dir = _resolve(self.temp_dir)
        self.hf_home = _resolve(self.hf_home)
        if self.database_url.startswith("sqlite:///") and not self.database_url.startswith(
            "sqlite:////"
        ):
            relative_path = self.database_url[len("sqlite:///") :]
            if relative_path != ":memory:":
                self.database_url = "sqlite:///" + str(_resolve(relative_path))
        if "/" in self.log_file or "\\" in self.log_file:
            raise ValueError("LOG_FILE must be a plain file name")
        return self

    @property
    def allowed_extension_set(self) -> set[str]:
        return set(self.allowed_extensions.split(","))

    @property
    def cors_origin_list(self) -> list[str]:
        """Configured origins, or the web UI's own address (and its localhost twin) by default."""
        configured = [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]
        if configured:
            return configured
        hosts = (
            {self.frontend_host, "localhost"}
            if self.frontend_host == "127.0.0.1"
            else {self.frontend_host}
        )
        return sorted(f"http://{host}:{self.frontend_port}" for host in hosts)

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def log_max_bytes(self) -> int:
        return parse_size(self.log_max_file_size)

    @property
    def log_path(self) -> Path:
        return self.log_dir / self.log_file

    @property
    def database_path(self) -> Path | None:
        if self.database_url.startswith("sqlite:///") and ":memory:" not in self.database_url:
            return Path(self.database_url[len("sqlite:///") :])
        return None

    @property
    def is_loopback(self) -> bool:
        return self.app_host in {"127.0.0.1", "localhost", "::1"}

    def ensure_directories(self) -> None:
        for directory in (
            self.data_dir,
            self.upload_dir,
            self.faiss_dir,
            self.model_cache_dir,
            self.log_dir,
            self.temp_dir,
            self.hf_home,
            self.data_dir / "run",
            self.data_dir / "backups",
        ):
            directory.mkdir(parents=True, exist_ok=True)


def apply_hf_environment(settings: Settings) -> None:
    """Export Hugging Face cache/offline flags before transformers is imported."""
    os.environ["HF_HOME"] = str(settings.hf_home)
    if settings.hf_token:
        os.environ.setdefault("HF_TOKEN", settings.hf_token)
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
    if settings.hf_hub_offline:
        os.environ["HF_HUB_OFFLINE"] = "1"
    if settings.transformers_offline:
        os.environ["TRANSFORMERS_OFFLINE"] = "1"


def describe_validation_error(error: ValidationError) -> str:
    """One readable line per invalid setting, naming the variable as written in config.env."""
    lines = []
    for problem in error.errors():
        variable = str(problem["loc"][0]).upper() if problem["loc"] else "configuration"
        lines.append(f"  - {variable}: {problem['msg']}")
    return "\n".join(lines)


@lru_cache
def get_settings() -> Settings:
    """Load and validate ``config.env`` plus environment overrides; raise ``ConfigurationError``."""
    if not CONFIG_FILE.is_file():
        raise ConfigurationError(
            f"Configuration file not found: {CONFIG_FILE}. "
            "Copy config.env.example to config.env and edit it."
        )
    try:
        settings = Settings()
    except ValidationError as error:
        raise ConfigurationError(
            f"Invalid configuration in {CONFIG_FILE.name}:\n{describe_validation_error(error)}"
        ) from error
    except (OSError, UnicodeDecodeError) as error:
        raise ConfigurationError(f"Cannot read {CONFIG_FILE}: {error}") from error
    apply_hf_environment(settings)
    return settings


def main() -> int:
    """``python -m app.core.config``: validate the configuration for start.sh."""
    try:
        settings = get_settings()
    except ConfigurationError as error:
        sys.stderr.write(f"{error}\n")
        return 1
    sys.stdout.write(f"{CONFIG_FILE.name} passed all checks; log file: {settings.log_path}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
