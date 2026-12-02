"""Reciprocal Rank Fusion with deterministic tie-breaking."""

from __future__ import annotations

from app.retrieval.types import Candidate, FusedCandidate


def reciprocal_rank_fusion(
    ranked_lists: dict[str, list[Candidate]], rank_constant: int = 60
) -> list[FusedCandidate]:
    """RRF(d) = sum over lists of 1 / (k + rank_list(d)). Ties: best rank, then chunk id."""
    fused: dict[str, FusedCandidate] = {}
    for name, candidates in ranked_lists.items():
        for cand in candidates:
            entry = fused.setdefault(cand.chunk_id, FusedCandidate(cand.chunk_id, 0.0))
            entry.score += 1.0 / (rank_constant + cand.rank)
            entry.ranks[name] = cand.rank
            entry.raw_scores[name] = cand.score
    return sorted(
        fused.values(),
        key=lambda fused_entry: (
            -round(fused_entry.score, 12),
            min(fused_entry.ranks.values()),
            fused_entry.chunk_id,
        ),
    )
