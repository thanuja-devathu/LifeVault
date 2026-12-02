from __future__ import annotations

import pytest

from app.evaluation.metrics import (
    ndcg_at_k,
    percentile,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from app.retrieval.fusion.rrf import reciprocal_rank_fusion
from app.retrieval.query_parser import parse_query
from app.retrieval.types import Candidate


def test_metrics() -> None:
    ranked = ["a", "b", "c", "d", "e"]
    relevant = {"b", "e", "z"}
    assert precision_at_k(ranked, relevant, 5) == pytest.approx(0.4)
    assert recall_at_k(ranked, relevant, 5) == pytest.approx(2 / 3)
    assert reciprocal_rank(ranked, relevant) == pytest.approx(0.5)
    assert reciprocal_rank(["x"], relevant) == 0.0
    assert 0 < ndcg_at_k(ranked, relevant, 5) < 1
    assert ndcg_at_k(["b", "e", "z"], relevant, 3) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        recall_at_k(ranked, set(), 5)


def test_percentile_nearest_rank() -> None:
    assert percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 95) == 10
    assert percentile([5], 95) == 5
    assert percentile([], 95) == 0.0


def test_rrf_scores_and_deterministic_ties() -> None:
    keyword_candidates = [Candidate("a", 1, 9.0), Candidate("b", 2, 8.0)]
    semantic_candidates = [Candidate("b", 1, 0.9), Candidate("c", 2, 0.8)]
    fused = reciprocal_rank_fusion(
        {"keyword": keyword_candidates, "semantic": semantic_candidates}, rank_constant=60
    )
    assert [fused_entry.chunk_id for fused_entry in fused] == ["b", "a", "c"]
    assert fused[0].score == pytest.approx(1 / 62 + 1 / 61)
    assert fused[0].ranks == {"keyword": 2, "semantic": 1}
    again = reciprocal_rank_fusion(
        {"semantic": semantic_candidates, "keyword": keyword_candidates}, rank_constant=60
    )
    assert [fused_entry.chunk_id for fused_entry in again] == [
        fused_entry.chunk_id for fused_entry in fused
    ]


def test_query_parser_is_safe_and_keeps_identifiers() -> None:
    parsed = parse_query('Find the "English proficiency" for ZX-90412 AND NEAR(x) " OR *')
    assert '"english proficiency"' in parsed.fts_query
    assert '"zx"' in parsed.fts_query and '"90412"' in parsed.fts_query
    assert "NEAR(" not in parsed.fts_query and "*" not in parsed.fts_query
    assert "the" not in parsed.terms
    assert parse_query("???").is_empty
    assert parse_query("the of").terms == ["the", "of"]
