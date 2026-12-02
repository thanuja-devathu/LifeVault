"""Semantic retriever: local Hugging Face query embedding + FAISS exact inner-product search."""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import SearchNotReady
from app.ingestion.embeddings.hf_embedder import EmbedderProvider
from app.retrieval.filters import SearchFilters, build_document_conditions
from app.retrieval.types import Candidate
from app.services.index_service import IndexService
from app.services.settings_service import SettingsService


class SemanticRetriever:
    """Ranks chunks by cosine similarity between the query vector and stored chunk vectors.

    Filters are applied in SQLite first, so FAISS only searches the allowed vector IDs. Chunks whose
    cosine similarity is below ``min_score`` are dropped, so unrelated queries return nothing
    instead of the "nearest" unrelated files. Raises
    ``SearchNotReady`` if the index was built with a different embedding model than configured.
    """

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        index: IndexService,
        provider: EmbedderProvider,
        settings: SettingsService,
        min_score: float = 0.0,
    ) -> None:
        self._sessions = session_factory
        self._index = index
        self._provider = provider
        self._settings = settings
        self._min_score = min_score

    def search(self, query: str, filters: SearchFilters, top_k: int) -> list[Candidate]:
        model_id = self._settings.embedding_model_id
        if not self._index.is_bound_to(model_id):
            raise SearchNotReady(
                "The embedding model was changed; re-index your files to use semantic search."
            )
        if self._index.store.count == 0:
            return []
        vector = self._provider.get(model_id).encode_query(query)
        clauses, params = build_document_conditions(filters)
        sql = text(
            "SELECT c.vector_id AS vector_id, c.id AS chunk_id FROM document_chunks c "
            "JOIN documents d ON d.id = c.document_id "
            f"WHERE c.vector_id IS NOT NULL AND {' AND '.join(clauses)}"
        )
        with self._sessions() as session:
            rows = session.execute(sql, params).all()
        by_vector = {int(row.vector_id): str(row.chunk_id) for row in rows}
        hits = self._index.search(vector, top_k, set(by_vector))
        return [
            Candidate(by_vector[hit.vector_id], rank, hit.score)
            for rank, hit in enumerate(hits, start=1)
            if hit.vector_id in by_vector and hit.score >= self._min_score
        ]
