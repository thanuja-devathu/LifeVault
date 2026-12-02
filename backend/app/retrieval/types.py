"""Retrieval data types shared by the keyword, semantic, fusion and rerank stages."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

SearchMode = Literal["keyword", "semantic", "hybrid", "hybrid_rerank"]
SEARCH_MODES: tuple[SearchMode, ...] = ("keyword", "semantic", "hybrid", "hybrid_rerank")


@dataclass(frozen=True)
class Candidate:
    """One chunk from a single ranked list (rank is 1-based)."""

    chunk_id: str
    rank: int
    score: float


@dataclass
class FusedCandidate:
    """A chunk after rank fusion: summed ``score`` plus each source list's rank and raw score."""

    chunk_id: str
    score: float
    ranks: dict[str, int] = field(default_factory=dict)
    raw_scores: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class RankedChunk:
    """A chunk in a final ranked list; list position is the rank.

    ``source`` names the stage that produced ``score`` (keyword, semantic, hybrid or rerank) and
    ``ranks`` keeps each retrieval arm's own rank for diagnostics.
    """

    chunk_id: str
    score: float
    source: str
    ranks: dict[str, int] = field(default_factory=dict)
