"""Settings, index metadata and search history."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, UTCDateTime, utcnow


class AppSetting(Base):
    """A user-overridden setting; ``key`` is ``group.name`` and ``value_json`` the typed value."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value_json: Mapped[Any] = mapped_column(JSON)
    value_type: Mapped[str] = mapped_column(String(16), default="str")
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class IndexMetadata(Base):
    """Singleton row (id=1) describing the active vector index."""

    __tablename__ = "index_metadata"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    embedding_model_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    embedding_revision: Mapped[str | None] = mapped_column(String(128), nullable=True)
    dimension: Mapped[int | None] = mapped_column(Integer, nullable=True)
    index_type: Mapped[str] = mapped_column(String(32), default="IndexFlatIP")
    normalized: Mapped[bool] = mapped_column(default=True)
    library_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    next_vector_id: Mapped[int] = mapped_column(Integer, default=1)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class SearchHistory(Base):
    """A submitted search query, stored only while the keep-search-history setting is on."""

    __tablename__ = "search_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    query: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)


class Metadata(Base):
    """Misc key/value state (e.g. last_indexed_at)."""

    __tablename__ = "kv_state"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
