"""Runs the same labelled query set through each retrieval method and persists the results."""

from __future__ import annotations

import time
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import NotFoundError, ValidationFailed
from app.core.logging import get_logger
from app.database.models import Document, EvaluationDataset, EvaluationResult, EvaluationRun
from app.evaluation.dataset import DatasetService
from app.evaluation.metrics import (
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from app.evaluation.outcomes import (
    LabelledQuery,
    MethodOutcome,
    machine_description,
    parse_filters,
)
from app.evaluation.reports import run_out
from app.file_search.service import FileSearchService
from app.retrieval.types import SEARCH_MODES, SearchMode
from app.schemas.evaluation import EvalRunOut
from app.schemas.search import SearchResponse
from app.services.index_service import IndexService
from app.services.settings_service import SettingsService

log = get_logger("evaluation")

DEFAULT_METHODS: tuple[SearchMode, ...] = ("keyword", "semantic", "hybrid")


class EvaluationRunner:
    """Replays a dataset's labelled queries through file search and scores each retrieval method.

    Runs are synchronous and persisted. A method that silently fell back to another mode is
    rejected rather than reported, so metrics always belong to the method named.
    """

    def __init__(
        self,
        env: Settings,
        session_factory: sessionmaker[Session],
        search: FileSearchService,
        datasets: DatasetService,
        index: IndexService,
        settings: SettingsService,
    ) -> None:
        self._env = env
        self._sessions = session_factory
        self._search = search
        self._datasets = datasets
        self._index = index
        self._settings = settings

    # ---- running ---------------------------------------------------------------------------
    def run(self, dataset_id: str, cutoff: int, methods: list[SearchMode] | None) -> EvalRunOut:
        """Evaluate ``methods`` (default keyword, semantic, hybrid) at cut-off ``k`` and store the run."""
        chosen = self._validate_methods(methods or list(DEFAULT_METHODS))
        started = time.perf_counter()
        dataset_name, queries, corpus_size = self._load_dataset(dataset_id)

        outcomes = [self._evaluate_method(method, queries, cutoff) for method in chosen]
        duration_ms = (time.perf_counter() - started) * 1000
        run_id = self._persist(
            dataset_id,
            dataset_name,
            cutoff,
            len(queries),
            duration_ms,
            chosen,
            corpus_size,
            outcomes,
        )
        log.info(
            "Evaluation run %s: dataset=%s queries=%d methods=%s duration_ms=%.0f",
            run_id,
            dataset_id,
            len(queries),
            ",".join(chosen),
            duration_ms,
        )
        return self.get_run(run_id, include_per_query=False)

    def _validate_methods(self, methods: list[SearchMode]) -> list[SearchMode]:
        for method in methods:
            if method not in SEARCH_MODES:
                raise ValidationFailed(f"Unknown method '{method}'")
        if "hybrid_rerank" in methods and not self._settings.reranker_enabled:
            raise ValidationFailed("Enable the reranker in Settings → Indexing to evaluate it")
        return methods

    def _load_dataset(self, dataset_id: str) -> tuple[str, list[LabelledQuery], int]:
        with self._sessions() as session:
            dataset = session.get(EvaluationDataset, dataset_id)
            if dataset is None:
                raise NotFoundError("Dataset not found")
            queries = []
            for query in dataset.queries:
                if self._datasets.has_unresolved_relevance(session, query):
                    raise ValidationFailed(
                        "This dataset has relevance labels that no longer match files in the "
                        "vault. Edit the dataset to use relevant_filenames, then run it again."
                    )
                queries.append(
                    LabelledQuery(
                        id=query.id,
                        text=query.query,
                        filters=parse_filters(query.filters_json),
                        relevant_document_ids=frozenset(
                            self._datasets.resolve_relevant_documents(session, query)
                        ),
                    )
                )
            corpus_size = int(session.scalar(select(func.count()).select_from(Document)) or 0)
            return dataset.name, queries, corpus_size

    def _evaluate_method(
        self, method: SearchMode, queries: list[LabelledQuery], cutoff: int
    ) -> MethodOutcome:
        outcome = MethodOutcome(method)
        for query in queries:
            response = self._search.search(query.text, method, query.filters, limit=cutoff)
            if response.mode != method:
                # Never report a fallback method's numbers under the requested method's name.
                raise ValidationFailed(
                    f"Method '{method}' could not run as configured: {'; '.join(response.warnings)}"
                )
            ranked = [result.document_id for result in response.results]
            outcome.latencies_ms.append(response.latency_ms)
            relevant = query.relevant_document_ids
            if not relevant:
                # Queries without labels are excluded from precision/recall/MRR averages.
                outcome.unlabelled += 1
                outcome.rows.append(self._row(query, method, ranked, 0.0, None, 0.0, response))
                continue
            precision = precision_at_k(ranked, relevant, cutoff)
            recall = recall_at_k(ranked, relevant, cutoff)
            reciprocal = reciprocal_rank(ranked, relevant)
            outcome.precisions.append(precision)
            outcome.recalls.append(recall)
            outcome.reciprocal_ranks.append(reciprocal)
            outcome.ndcgs.append(ndcg_at_k(ranked, relevant, cutoff))
            outcome.rows.append(
                self._row(query, method, ranked, precision, recall, reciprocal, response)
            )
        return outcome

    @staticmethod
    def _row(
        query: LabelledQuery,
        method: SearchMode,
        ranked: list[str],
        precision: float,
        recall: float | None,
        reciprocal: float,
        response: SearchResponse,
    ) -> EvaluationResult:
        return EvaluationResult(
            run_id="",
            query_id=query.id,
            query_text=query.text,
            method=method,
            ranked_document_ids=ranked,
            precision=precision,
            recall=recall,
            reciprocal_rank=reciprocal,
            latency_ms=response.latency_ms,
        )

    def _config_snapshot(self, methods: list[SearchMode], corpus_size: int) -> dict[str, Any]:
        reranker = (
            str(self._settings.get("indexing", "reranker_model_id"))
            if "hybrid_rerank" in methods
            else None
        )
        return {
            "rrf_k": self._env.rrf_k,
            "keyword_top_k": self._env.keyword_top_k,
            "semantic_top_k": self._env.semantic_top_k,
            "rerank_top_k": self._env.rerank_top_k,
            "embedding_model_id": self._settings.embedding_model_id,
            "reranker_model_id": reranker,
            "chunk_target_tokens": self._settings.chunk_target_tokens,
            "chunk_overlap_tokens": self._settings.chunk_overlap_tokens,
            "index_version": self._index.version_label(),
            "corpus_documents": corpus_size,
            "machine": machine_description(),
        }

    def _persist(
        self,
        dataset_id: str,
        dataset_name: str,
        cutoff: int,
        query_count: int,
        duration_ms: float,
        methods: list[SearchMode],
        corpus_size: int,
        outcomes: list[MethodOutcome],
    ) -> str:
        with self._sessions() as session:
            run = EvaluationRun(
                dataset_id=dataset_id,
                dataset_name=dataset_name,
                k=cutoff,
                query_count=query_count,
                duration_ms=round(duration_ms, 2),
                config_json=self._config_snapshot(methods, corpus_size),
                methods_json=[method_outcome.summary().model_dump() for method_outcome in outcomes],
            )
            session.add(run)
            session.flush()
            for outcome in outcomes:
                for row in outcome.rows:
                    row.run_id = run.id
                    session.add(row)
            session.commit()
            return run.id

    # ---- reading ---------------------------------------------------------------------------
    def list_runs(self, limit: int) -> list[EvalRunOut]:
        with self._sessions() as session:
            runs = session.scalars(
                select(EvaluationRun).order_by(EvaluationRun.created_at.desc()).limit(limit)
            )
            return [run_out(run, include_per_query=False) for run in runs]

    def get_run(self, run_id: str, *, include_per_query: bool = True) -> EvalRunOut:
        with self._sessions() as session:
            run = session.get(EvaluationRun, run_id)
            if run is None:
                raise NotFoundError("Evaluation run not found")
            return run_out(run, include_per_query=include_per_query)
