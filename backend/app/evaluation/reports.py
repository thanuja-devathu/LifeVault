"""Maps persisted evaluation rows to API response models."""

from __future__ import annotations

from app.database.models import EvaluationResult, EvaluationRun
from app.schemas.evaluation import EvalMethodResult, EvalPerQuery, EvalRunOut


def per_query_out(row: EvaluationResult) -> EvalPerQuery:
    # model_validate checks that the stored method name is a valid SearchMode literal.
    return EvalPerQuery.model_validate(
        {
            "query_id": row.query_id,
            "query": row.query_text,
            "method": row.method,
            "ranked_document_ids": list(row.ranked_document_ids),
            "precision": row.precision,
            "recall": row.recall,
            "reciprocal_rank": row.reciprocal_rank,
            "latency_ms": row.latency_ms,
        }
    )


def run_out(run: EvaluationRun, include_per_query: bool) -> EvalRunOut:
    return EvalRunOut(
        id=run.id,
        dataset_id=run.dataset_id,
        dataset_name=run.dataset_name,
        created_at=run.created_at,
        k=run.k,
        query_count=run.query_count,
        duration_ms=run.duration_ms,
        config=run.config_json,
        methods=[EvalMethodResult(**method_result) for method_result in run.methods_json],
        per_query=[per_query_out(query_result) for query_result in run.results]
        if include_per_query
        else None,
    )
