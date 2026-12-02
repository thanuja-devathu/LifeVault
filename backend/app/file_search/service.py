"""File search: shared retrieval, then document grouping, sorting, facets and snippets."""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import replace

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.database.models import Collection, document_collections
from app.file_search.ranking import EXTRA_CHUNKS, DocumentGroup, rank_documents
from app.retrieval.filters import SearchFilters
from app.retrieval.results import RetrievalResult
from app.retrieval.service import RetrievalService
from app.retrieval.snippets import make_snippet
from app.retrieval.types import SearchMode
from app.schemas.common import CollectionRef, locator_model
from app.schemas.documents import DocumentMatch
from app.schemas.search import Facets, MatchOut, SearchResponse, SearchResultOut

# Fixed so ``total`` and the ranking do not change from page to page; ``total`` counts the
# documents among the best POOL_CHUNKS matching passages.
POOL_CHUNKS = 200
MORE_MATCHES_SHOWN = EXTRA_CHUNKS + 2
DOCUMENT_MATCHES_POOL = 20
DOCUMENT_MATCHES_SHOWN = 10


class FileSearchService:
    """Document-level search: groups retrieved chunks by file, then filters, sorts and paginates.

    Score semantics come from the retrieval stage; they are ranking scores, not probabilities.
    """

    def __init__(
        self, env: Settings, session_factory: sessionmaker[Session], retrieval: RetrievalService
    ) -> None:
        self._env = env
        self._sessions = session_factory
        self._retrieval = retrieval

    def search(
        self,
        query: str,
        mode: SearchMode,
        filters: SearchFilters,
        limit: int,
        offset: int = 0,
        sort: str = "relevance",
    ) -> SearchResponse:
        """Return one page of documents ranked by their best chunk.

        ``offset`` is a 0-based document offset. File-type facets are counted before the file-type
        filter is applied so the UI can show every type.
        """
        started = time.perf_counter()
        # Retrieve without the file-type filter so facets can show counts for every type.
        result = self._retrieval.retrieve(query, mode, replace(filters, file_types=[]), POOL_CHUNKS)
        groups = rank_documents(result.chunks, result.query.terms)
        facets = Counter(group.best.extension for group in groups)
        groups = self._filter_types(groups, filters.file_types)
        groups = self._sort(groups, sort)

        page = groups[offset : offset + limit]
        collections = self._collections_for([page_group.best.document_id for page_group in page])
        results = [
            self._to_result(group, result, collections.get(group.best.document_id, []), rank)
            for rank, group in enumerate(page, start=offset + 1)
        ]
        return SearchResponse(
            query=query,
            mode=result.mode_used,
            filters=filters.to_dict(),
            results=results,
            total=len(groups),
            latency_ms=round((time.perf_counter() - started) * 1000, 2),
            index_version=result.index_version,
            facets=Facets(file_types=dict(facets)),
            timings=result.timings,
            warnings=result.warnings,
        )

    def document_matches(
        self, document_id: str, query: str, mode: SearchMode
    ) -> list[DocumentMatch]:
        """Best-matching chunks inside a single document (the viewer's Matches tab)."""
        result = self._retrieval.retrieve(
            query, mode, SearchFilters(document_id=document_id), DOCUMENT_MATCHES_POOL
        )
        matches = []
        for chunk in result.chunks[:DOCUMENT_MATCHES_SHOWN]:
            snippet, _ = make_snippet(chunk.text, result.query)
            matches.append(
                DocumentMatch(
                    chunk_id=chunk.chunk_id,
                    snippet=snippet,
                    source=locator_model(chunk.locator),
                    score=round(chunk.score, 6),
                )
            )
        return matches

    # ---- helpers ------------------------------------------------------------------------------
    @staticmethod
    def _filter_types(groups: list[DocumentGroup], file_types: list[str]) -> list[DocumentGroup]:
        wanted = {extension.lower().lstrip(".") for extension in file_types}
        return [group for group in groups if group.best.extension in wanted] if wanted else groups

    @staticmethod
    def _sort(groups: list[DocumentGroup], sort: str) -> list[DocumentGroup]:
        if sort == "newest":
            return sorted(groups, key=lambda group: group.best.modified_at, reverse=True)
        if sort == "oldest":
            return sorted(groups, key=lambda group: group.best.modified_at)
        return groups

    @staticmethod
    def _to_result(
        group: DocumentGroup, result: RetrievalResult, collections: list[CollectionRef], rank: int
    ) -> SearchResultOut:
        best = group.best
        snippet, terms = make_snippet(best.text, result.query)
        matches: list[MatchOut] = []
        for extra in group.chunks[1 : 1 + MORE_MATCHES_SHOWN]:
            extra_snippet, extra_terms = make_snippet(extra.text, result.query)
            terms = list(dict.fromkeys([*terms, *extra_terms]))
            matches.append(
                MatchOut(
                    chunk_id=extra.chunk_id,
                    snippet=extra_snippet,
                    source=locator_model(extra.locator),
                    score=extra.score,
                )
            )
        return SearchResultOut(
            document_id=best.document_id,
            filename=best.filename,
            extension=best.extension,
            mime_type=best.mime_type,
            file_size_bytes=best.file_size_bytes,
            created_at=best.created_at,
            modified_at=best.modified_at,
            chunk_id=best.chunk_id,
            snippet=snippet,
            highlight_terms=terms,
            source=locator_model(best.locator),
            rank=rank,
            score=round(best.score, 6),
            score_label=best.score_label,
            matches=matches,
            collections=collections,
        )

    def _collections_for(self, document_ids: list[str]) -> dict[str, list[CollectionRef]]:
        if not document_ids:
            return {}
        by_document: dict[str, list[CollectionRef]] = {}
        with self._sessions() as session:
            rows = session.execute(
                select(document_collections.c.document_id, Collection.id, Collection.name)
                .join(Collection, Collection.id == document_collections.c.collection_id)
                .where(document_collections.c.document_id.in_(document_ids))
                .order_by(Collection.name)
            )
            for document_id, collection_id, name in rows:
                by_document.setdefault(document_id, []).append(
                    CollectionRef(id=collection_id, name=name)
                )
        return by_document
