"""Runtime-editable settings: environment defaults overlaid with values persisted in SQLite."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import ValidationFailed
from app.database.models import AppSetting
from app.ingestion.embeddings.hf_embedder import model_cached

SettingType = Literal["bool", "int", "str", "enum"]


@dataclass(frozen=True)
class SettingDef:
    """Definition of one editable setting: type, default, bounds and side effects.

    ``triggers_reindex`` means changing it invalidates existing chunks or vectors;
    ``restart_required`` means it only takes effect after the backend restarts.
    """

    group: str
    key: str
    type: SettingType
    default: Any
    minimum: int | None = None
    maximum: int | None = None
    choices: tuple[str, ...] = ()
    triggers_reindex: bool = False
    restart_required: bool = False


class SettingsService:
    """Typed, validated settings with environment defaults overridden by values stored in SQLite.

    Values are cached in memory and the cache is guarded by a lock; ``patch`` is the only writer.
    """

    def __init__(self, env: Settings, session_factory: sessionmaker[Session]) -> None:
        self._env = env
        self._sessions = session_factory
        self._lock = threading.Lock()
        self._cache: dict[str, Any] | None = None
        self.definitions: dict[tuple[str, str], SettingDef] = {
            (definition.group, definition.key): definition
            for definition in self._build_definitions()
        }

    def _build_definitions(self) -> list[SettingDef]:
        env = self._env
        modes = ("keyword", "semantic", "hybrid", "hybrid_rerank")
        return [
            SettingDef(
                "general", "default_search_mode", "enum", env.default_search_mode, choices=modes
            ),
            SettingDef("general", "default_result_limit", "int", env.default_result_limit, 1, 50),
            SettingDef("general", "theme", "enum", "light", choices=("light", "dark", "system")),
            SettingDef(
                "general", "startup_page", "enum", "home", choices=("home", "search", "files")
            ),
            SettingDef("general", "auto_index", "bool", True),
            SettingDef("general", "show_preview", "bool", True),
            SettingDef("general", "keep_search_history", "bool", True),
            SettingDef(
                "indexing",
                "embedding_model_id",
                "str",
                env.hf_embedding_model_id,
                triggers_reindex=True,
            ),
            SettingDef(
                "indexing",
                "chunk_target_tokens",
                "int",
                env.chunk_target_tokens,
                50,
                2000,
                triggers_reindex=True,
            ),
            SettingDef(
                "indexing",
                "chunk_overlap_tokens",
                "int",
                env.chunk_overlap_tokens,
                0,
                500,
                triggers_reindex=True,
            ),
            SettingDef("indexing", "ocr_enabled", "bool", env.ocr_enabled),
            SettingDef("indexing", "ocr_languages", "str", env.ocr_languages),
            SettingDef("indexing", "embedding_batch_size", "int", env.embedding_batch_size, 1, 512),
            SettingDef(
                "indexing",
                "ingestion_workers",
                "int",
                env.ingestion_workers,
                1,
                16,
                restart_required=True,
            ),
            SettingDef("indexing", "reranker_enabled", "bool", env.hf_reranker_enabled),
            SettingDef("indexing", "reranker_model_id", "str", env.hf_reranker_model_id),
            SettingDef("indexing", "max_upload_mb", "int", env.max_upload_mb, 1, 2048),
            SettingDef(
                "storage", "storage_budget_mb", "int", env.storage_budget_mb, -1, 10_000_000
            ),
        ]

    # ---- reads -----------------------------------------------------------------------------
    def _load(self) -> dict[str, Any]:
        with self._lock:
            if self._cache is None:
                with self._sessions() as session:
                    stored = {
                        setting_row.key: setting_row.value_json
                        for setting_row in session.query(AppSetting).all()
                    }
                values: dict[str, Any] = {}
                for (group, key), definition in self.definitions.items():
                    values[f"{group}.{key}"] = stored.get(f"{group}.{key}", definition.default)
                self._cache = values
            return self._cache

    def get(self, group: str, key: str) -> Any:
        return self._load()[f"{group}.{key}"]

    def as_nested(self) -> dict[str, dict[str, Any]]:
        values = self._load()
        nested: dict[str, dict[str, Any]] = {"general": {}, "indexing": {}, "storage": {}}
        for group, key in self.definitions:
            nested[group][key] = values[f"{group}.{key}"]
        return nested

    # convenience accessors used by services
    @property
    def embedding_model_id(self) -> str:
        return str(self.get("indexing", "embedding_model_id"))

    @property
    def chunk_target_tokens(self) -> int:
        return int(self.get("indexing", "chunk_target_tokens"))

    @property
    def chunk_overlap_tokens(self) -> int:
        return int(self.get("indexing", "chunk_overlap_tokens"))

    @property
    def max_upload_bytes(self) -> int:
        return int(self.get("indexing", "max_upload_mb")) * 1024 * 1024

    @property
    def reranker_enabled(self) -> bool:
        return bool(self.get("indexing", "reranker_enabled"))

    # ---- writes ----------------------------------------------------------------------------
    def patch(self, partial: dict[str, dict[str, Any]]) -> tuple[bool, list[str]]:
        """Validate and persist a partial nested update. Returns (reindex_required, warnings)."""
        current = self._load()
        updates: dict[str, Any] = {}
        reindex = False
        warnings: list[str] = []
        for group, items in partial.items():
            for key, raw in (items or {}).items():
                definition = self.definitions.get((group, key))
                if definition is None:
                    raise ValidationFailed(f"Unknown setting '{group}.{key}'")
                value = self._coerce(definition, raw)
                if value != current[f"{group}.{key}"]:
                    updates[f"{group}.{key}"] = value
                    reindex = reindex or definition.triggers_reindex
                    if definition.restart_required:
                        warnings.append(f"'{key}' takes effect after the backend restarts")
        merged = {**current, **updates}
        if int(merged["indexing.chunk_overlap_tokens"]) >= int(
            merged["indexing.chunk_target_tokens"]
        ):
            raise ValidationFailed("Chunk overlap must be smaller than the chunk size")
        if "indexing.embedding_model_id" in updates:
            model_id = updates["indexing.embedding_model_id"]
            if not model_cached(model_id):
                warnings.append(
                    f"Model '{model_id}' is not cached locally. Run: "
                    f"python scripts/download_models.py {model_id}"
                )
        with self._sessions() as session:
            for full_key, value in updates.items():
                group, key = full_key.split(".", 1)
                row = session.get(AppSetting, full_key)
                setting_definition = self.definitions[(group, key)]
                if row is None:
                    session.add(
                        AppSetting(
                            key=full_key, value_json=value, value_type=setting_definition.type
                        )
                    )
                else:
                    row.value_json = value
            session.commit()
        with self._lock:
            self._cache = None
        return reindex, warnings

    @staticmethod
    def _coerce(definition: SettingDef, raw: Any) -> Any:
        name = f"{definition.group}.{definition.key}"
        if definition.type == "bool":
            if not isinstance(raw, bool):
                raise ValidationFailed(f"'{name}' must be true or false")
            return raw
        if definition.type == "int":
            if isinstance(raw, bool) or not isinstance(raw, int):
                raise ValidationFailed(f"'{name}' must be an integer")
            minimum, maximum = definition.minimum, definition.maximum
            if (minimum is not None and raw < minimum) or (maximum is not None and raw > maximum):
                raise ValidationFailed(f"'{name}' must be between {minimum} and {maximum}")
            return raw
        if not isinstance(raw, str) or not raw.strip():
            raise ValidationFailed(f"'{name}' must be a non-empty string")
        value = raw.strip()
        if definition.type == "enum" and value not in definition.choices:
            raise ValidationFailed(f"'{name}' must be one of: {', '.join(definition.choices)}")
        if len(value) > 256:
            raise ValidationFailed(f"'{name}' is too long")
        return value
