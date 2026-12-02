"""Evaluation datasets, labelled queries, runs and per-query results."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, UTCDateTime, new_id, utcnow


class EvaluationDataset(Base):
    """A named set of labelled queries used to benchmark retrieval quality."""

    __tablename__ = "evaluation_datasets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    queries: Mapped[list[EvaluationQuery]] = relationship(
        back_populates="dataset",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="EvaluationQuery.position",
    )


class EvaluationQuery(Base):
    """A query in a dataset; ``position`` orders it and ``filters_json`` holds search filters."""

    __tablename__ = "evaluation_queries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    dataset_id: Mapped[str] = mapped_column(
        ForeignKey("evaluation_datasets.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer, default=0)
    query: Mapped[str] = mapped_column(String(500))
    category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    filters_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    dataset: Mapped[EvaluationDataset] = relationship(back_populates="queries")
    relevance: Mapped[list[EvaluationRelevance]] = relationship(
        back_populates="query", cascade="all, delete-orphan", passive_deletes=True
    )


class EvaluationRelevance(Base):
    """A graded relevance label linking a query to a document (and optionally a chunk).

    IDs are plain strings without foreign keys, so labels remain after a document is deleted.
    """

    __tablename__ = "evaluation_relevance"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    query_id: Mapped[str] = mapped_column(
        ForeignKey("evaluation_queries.id", ondelete="CASCADE"), index=True
    )
    # IDs have no FK so labels survive deletion; filenames keep them usable after re-upload.
    document_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    relevant_filename: Mapped[str | None] = mapped_column(String(512), nullable=True)
    chunk_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    grade: Mapped[int] = mapped_column(Integer, default=1)

    query: Mapped[EvaluationQuery] = relationship(back_populates="relevance")


class EvaluationRun(Base):
    """One execution of a dataset at cut-off ``k``, with the config and per-method summaries.

    ``dataset_name`` is copied so the run stays readable if the dataset is deleted;
    ``duration_ms`` is the total wall-clock time in milliseconds.
    """

    __tablename__ = "evaluation_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    dataset_id: Mapped[str | None] = mapped_column(
        ForeignKey("evaluation_datasets.id", ondelete="SET NULL"), nullable=True
    )
    dataset_name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    k: Mapped[int] = mapped_column(Integer)
    query_count: Mapped[int] = mapped_column(Integer)
    duration_ms: Mapped[float] = mapped_column(Float)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    methods_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON)

    results: Mapped[list[EvaluationResult]] = relationship(
        back_populates="run", cascade="all, delete-orphan", passive_deletes=True
    )


class EvaluationResult(Base):
    """Metrics for one query under one retrieval method within a run.

    ``recall`` is null when the query has no known relevant documents; ``latency_ms`` is in
    milliseconds.
    """

    __tablename__ = "evaluation_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("evaluation_runs.id", ondelete="CASCADE"), index=True
    )
    query_id: Mapped[str] = mapped_column(String(36))
    query_text: Mapped[str] = mapped_column(String(500))
    method: Mapped[str] = mapped_column(String(24))
    ranked_document_ids: Mapped[list[str]] = mapped_column(JSON)
    precision: Mapped[float] = mapped_column(Float)
    recall: Mapped[float | None] = mapped_column(Float, nullable=True)
    reciprocal_rank: Mapped[float] = mapped_column(Float)
    latency_ms: Mapped[float] = mapped_column(Float)

    run: Mapped[EvaluationRun] = relationship(back_populates="results")
