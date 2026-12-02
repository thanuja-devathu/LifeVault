"""SQLite FTS5 / BM25 keyword retriever."""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.retrieval.filters import SearchFilters, build_document_conditions
from app.retrieval.query_parser import ParsedQuery
from app.retrieval.types import Candidate

FILENAME_WEIGHT = 0.6


class KeywordRetriever:
    """Ranks chunks with SQLite FTS5 BM25 over chunk text and filename, indexed documents only."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sessions = session_factory

    def search(self, query: ParsedQuery, filters: SearchFilters, top_k: int) -> list[Candidate]:
        if query.is_empty:
            return []
        clauses, params = build_document_conditions(filters)
        sql = text(
            "SELECT chunk_fts.chunk_id AS chunk_id, "
            f"bm25(chunk_fts, 1.0, {FILENAME_WEIGHT}) AS score "
            "FROM chunk_fts "
            "JOIN document_chunks c ON c.id = chunk_fts.chunk_id "
            "JOIN documents d ON d.id = c.document_id "
            f"WHERE chunk_fts MATCH :q AND {' AND '.join(clauses)} "
            "ORDER BY score, chunk_fts.chunk_id LIMIT :limit"
        )
        with self._sessions() as session:
            rows = session.execute(sql, {**params, "q": query.fts_query, "limit": top_k}).all()
        # bm25() is lower-is-better (negative); expose a positive higher-is-better score.
        return [
            Candidate(row.chunk_id, i, -float(row.score)) for i, row in enumerate(rows, start=1)
        ]
