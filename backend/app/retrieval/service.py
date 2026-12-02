"""The shared retrieval pipeline used by file search, question answering and evaluation.

Pipeline: query analysis -> keyword and semantic arms (concurrent) -> RRF fusion ->
optional cross-encoder rerank -> chunk resolution. It knows nothing about LLM generation.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import TypeVar

from app.core.config import Settings
from app.core.errors import SearchNotReady
from app.core.logging import get_logger
from app.retrieval.filters import SearchFilters
from app.retrieval.fusion.rrf import reciprocal_rank_fusion
from app.retrieval.keyword.fts_retriever import KeywordRetriever
from app.retrieval.query_parser import ParsedQuery, parse_query
from app.retrieval.reranking.cross_encoder import RerankerProvider
from app.retrieval.resolver import ChunkResolver
from app.retrieval.results import ResolvedChunk, RetrievalResult
from app.retrieval.semantic.faiss_retriever import SemanticRetriever
from app.retrieval.types import Candidate, RankedChunk, SearchMode
from app.services.index_service import IndexService
from app.services.settings_service import SettingsService

__all__ = ["ResolvedChunk", "RetrievalResult", "RetrievalService"]

log = get_logger("retrieval")

T = TypeVar("T")


class RetrievalService:
    """Retrieves ranked chunks for a query in keyword, semantic, hybrid or hybrid_rerank mode.

    The semantic and rerank stages degrade gracefully in hybrid modes (a warning is returned and
    ``mode_used`` reflects the fallback) but raise ``SearchNotReady`` when semantic mode is requested.
    """

    def __init__(
        self,
        env: Settings,
        keyword: KeywordRetriever,
        semantic: SemanticRetriever,
        reranker: RerankerProvider,
        resolver: ChunkResolver,
        index: IndexService,
        settings: SettingsService,
    ) -> None:
        self._env = env
        self._keyword = keyword
        self._semantic = semantic
        self._reranker = reranker
        self._resolver = resolver
        self._index = index
        self._settings = settings
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="retrieve")

    def retrieve(
        self,
        query: str,
        mode: SearchMode,
        filters: SearchFilters,
        pool_size: int | None = None,
    ) -> RetrievalResult:
        parsed = parse_query(query)
        warnings: list[str] = []
        timings: dict[str, float] = {}
        mode_used = mode

        keyword_list, semantic_list, semantic_warning = self._run_arms(
            parsed, mode, filters, pool_size or 0, timings
        )
        if semantic_warning:
            warnings.append(semantic_warning)
            mode_used = "keyword"

        started = time.perf_counter()
        ranked = self._combine(mode, mode_used, keyword_list, semantic_list)
        timings["fusion_ms"] = (time.perf_counter() - started) * 1000
        candidate_count = len(ranked)

        if mode == "hybrid_rerank" and mode_used != "keyword":
            ranked, rerank_warning = self._rerank(parsed, ranked, timings)
            if rerank_warning:
                warnings.append(rerank_warning)
                mode_used = "hybrid"

        return RetrievalResult(
            query=parsed,
            mode_used=mode_used,
            chunks=self._resolver.resolve(ranked),
            timings={name: round(value, 2) for name, value in timings.items()},
            warnings=warnings,
            candidate_count=candidate_count,
            index_version=self._index.version_label(),
        )

    # ---- retrieval arms -----------------------------------------------------------------------
    def _run_arms(
        self,
        parsed: ParsedQuery,
        mode: SearchMode,
        filters: SearchFilters,
        pool_size: int,
        timings: dict[str, float],
    ) -> tuple[list[Candidate], list[Candidate], str | None]:
        """Run keyword and semantic retrieval concurrently.

        Returns the two ranked lists and, when the semantic arm is unavailable in a mode that can
        degrade gracefully, a warning (the caller then falls back to keyword-only).
        """
        keyword_future = semantic_future = None
        if mode != "semantic":
            keyword_future = self._pool.submit(
                self._timed,
                "keyword_ms",
                timings,
                lambda: self._keyword.search(
                    parsed, filters, max(self._env.keyword_top_k, pool_size)
                ),
            )
        if mode != "keyword" and parsed.normalized:
            semantic_future = self._pool.submit(
                self._timed,
                "semantic_ms",
                timings,
                lambda: self._semantic.search(
                    parsed.normalized, filters, max(self._env.semantic_top_k, pool_size)
                ),
            )
        keyword_list = keyword_future.result() if keyword_future else []
        if semantic_future is None:
            return keyword_list, [], None
        try:
            return keyword_list, semantic_future.result(), None
        except SearchNotReady as exc:
            if mode == "semantic":
                raise
            return (
                keyword_list,
                [],
                f"Semantic search unavailable, used keyword only: {exc.message}",
            )

    @staticmethod
    def _timed(name: str, timings: dict[str, float], work: Callable[[], T]) -> T:
        started = time.perf_counter()
        try:
            return work()
        finally:
            timings[name] = (time.perf_counter() - started) * 1000

    def _combine(
        self,
        mode: SearchMode,
        mode_used: SearchMode,
        keyword_list: list[Candidate],
        semantic_list: list[Candidate],
    ) -> list[RankedChunk]:
        if mode == "keyword" or (mode != "semantic" and mode_used == "keyword"):
            return [
                RankedChunk(
                    candidate.chunk_id, candidate.score, "keyword", {"keyword": candidate.rank}
                )
                for candidate in keyword_list
            ]
        if mode == "semantic":
            return [
                RankedChunk(
                    candidate.chunk_id, candidate.score, "semantic", {"semantic": candidate.rank}
                )
                for candidate in semantic_list
            ]
        fused = reciprocal_rank_fusion(
            {"keyword": keyword_list, "semantic": semantic_list}, self._env.rrf_k
        )
        return [
            RankedChunk(fused_chunk.chunk_id, fused_chunk.score, "hybrid", fused_chunk.ranks)
            for fused_chunk in fused
        ]

    # ---- reranking ----------------------------------------------------------------------------
    def _rerank(
        self, parsed: ParsedQuery, ranked: list[RankedChunk], timings: dict[str, float]
    ) -> tuple[list[RankedChunk], str | None]:
        """Rerank the top candidates with the local cross-encoder; fall back to hybrid order."""
        if not self._settings.reranker_enabled:
            return ranked, "Reranker is disabled in settings; used hybrid ranking."
        head, tail = ranked[: self._env.rerank_top_k], ranked[self._env.rerank_top_k :]
        if not head:
            return ranked, None
        model_id = str(self._settings.get("indexing", "reranker_model_id"))
        started = time.perf_counter()
        try:
            texts = self._resolver.texts([ranked_chunk.chunk_id for ranked_chunk in head])
            scores = self._reranker.score(
                model_id,
                parsed.normalized,
                [texts.get(ranked_chunk.chunk_id, "") for ranked_chunk in head],
            )
        except SearchNotReady as exc:
            return ranked, f"Reranker unavailable, used hybrid ranking: {exc.message}"
        timings["rerank_ms"] = (time.perf_counter() - started) * 1000
        order = sorted(range(len(head)), key=lambda i: (-scores[i], i))
        reranked = [
            RankedChunk(head[i].chunk_id, scores[i], "rerank", head[i].ranks) for i in order
        ]
        return reranked + tail, None
