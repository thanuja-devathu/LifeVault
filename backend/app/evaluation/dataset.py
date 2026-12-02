"""Evaluation datasets (labelled queries) and persistence of runs."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import NotFoundError, ValidationFailed
from app.database.models import (
    Document,
    DocumentChunk,
    EvaluationDataset,
    EvaluationQuery,
    EvaluationRelevance,
)
from app.schemas.evaluation import EvalDatasetIn, EvalDatasetOut, EvalQueryOut


class DatasetService:
    """Manages evaluation datasets and their relevance labels."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sessions = session_factory

    def create(self, payload: EvalDatasetIn) -> EvalDatasetOut:
        with self._sessions() as session:
            dataset = EvaluationDataset()
            session.add(dataset)
            self._apply_payload(session, dataset, payload)
            session.commit()
            return self._out(session, dataset, include_queries=True)

    def update(self, dataset_id: str, payload: EvalDatasetIn) -> EvalDatasetOut:
        with self._sessions() as session:
            dataset = session.get(EvaluationDataset, dataset_id)
            if dataset is None:
                raise NotFoundError("Dataset not found")
            self._apply_payload(session, dataset, payload)
            session.commit()
            return self._out(session, dataset, include_queries=True)

    @staticmethod
    def _apply_payload(
        session: Session, dataset: EvaluationDataset, payload: EvalDatasetIn
    ) -> None:
        dataset.name = payload.name.strip()
        dataset.description = payload.description or None
        queries: list[EvaluationQuery] = []
        unknown: set[str] = set()
        for position, spec in enumerate(payload.queries):
            doc_ids = set(spec.relevant_document_ids)
            document_names: dict[str, str] = {}
            if doc_ids:
                current_documents = list(
                    session.execute(
                        select(Document.id, Document.original_filename).where(
                            Document.id.in_(doc_ids)
                        )
                    )
                )
                document_names.update(
                    (document_id, filename) for document_id, filename in current_documents
                )
                if spec.relevant_filenames:
                    doc_ids.intersection_update(document_names)

            for name in spec.relevant_filenames:
                found = list(
                    session.scalars(
                        select(Document).where(
                            func.lower(Document.original_filename) == name.strip().lower()
                        )
                    )
                )
                if not found:
                    unknown.add(name)
                for document in found:
                    doc_ids.add(document.id)
                    document_names[document.id] = document.original_filename

            chunk_ids = list(dict.fromkeys(spec.relevant_chunk_ids))
            chunk_names: dict[str, str] = {}
            if chunk_ids:
                chunk_names.update(
                    session.execute(
                        select(DocumentChunk.id, Document.original_filename)
                        .join(Document, Document.id == DocumentChunk.document_id)
                        .where(DocumentChunk.id.in_(chunk_ids))
                    ).all()
                )
            queries.append(
                EvaluationQuery(
                    position=position,
                    query=spec.query.strip(),
                    category=spec.category,
                    notes=spec.notes,
                    filters_json=spec.filters,
                    relevance=[
                        *(
                            EvaluationRelevance(
                                document_id=document_id,
                                relevant_filename=document_names.get(document_id),
                            )
                            for document_id in sorted(doc_ids)
                        ),
                        *(
                            EvaluationRelevance(
                                chunk_id=chunk_id, relevant_filename=chunk_names.get(chunk_id)
                            )
                            for chunk_id in chunk_ids
                        ),
                    ],
                )
            )
        if unknown:
            raise ValidationFailed(
                "Unknown filenames in relevant_filenames: " + ", ".join(sorted(unknown))
            )
        dataset.queries = queries

    def list_all(self) -> list[EvalDatasetOut]:
        with self._sessions() as session:
            rows = session.scalars(
                select(EvaluationDataset).order_by(EvaluationDataset.created_at.desc())
            )
            return [self._out(session, dataset, include_queries=False) for dataset in rows]

    def get(self, dataset_id: str) -> EvalDatasetOut:
        with self._sessions() as session:
            dataset = session.get(EvaluationDataset, dataset_id)
            if dataset is None:
                raise NotFoundError("Dataset not found")
            return self._out(session, dataset, include_queries=True)

    def delete(self, dataset_id: str) -> None:
        with self._sessions() as session:
            dataset = session.get(EvaluationDataset, dataset_id)
            if dataset is None:
                raise NotFoundError("Dataset not found")
            session.delete(dataset)
            session.commit()

    def resolve_relevant_documents(self, session: Session, query: EvaluationQuery) -> set[str]:
        """Resolve labels against current documents, preferring stable filenames to old IDs."""
        document_ids = {
            relevance.document_id for relevance in query.relevance if relevance.document_id
        }
        filenames = {
            relevance.relevant_filename.casefold()
            for relevance in query.relevance
            if relevance.relevant_filename
        }
        chunk_ids = {relevance.chunk_id for relevance in query.relevance if relevance.chunk_id}
        documents_by_id: dict[str, str] = {}
        if document_ids:
            documents_by_id.update(
                session.execute(
                    select(Document.id, Document.original_filename).where(
                        Document.id.in_(document_ids)
                    )
                ).all()
            )
        documents_by_filename: dict[str, set[str]] = {}
        if filenames:
            for document_id, filename in session.execute(
                select(Document.id, Document.original_filename).where(
                    func.lower(Document.original_filename).in_(filenames)
                )
            ):
                documents_by_filename.setdefault(filename.casefold(), set()).add(document_id)
        document_ids_by_chunk: dict[str, str] = {}
        if chunk_ids:
            document_ids_by_chunk.update(
                session.execute(
                    select(DocumentChunk.id, DocumentChunk.document_id).where(
                        DocumentChunk.id.in_(chunk_ids)
                    )
                ).all()
            )

        docs: set[str] = set()
        for relevance in query.relevance:
            if relevance.relevant_filename:
                current_ids = documents_by_filename.get(
                    relevance.relevant_filename.casefold(), set()
                )
                docs.update(
                    current_ids
                    or (
                        {relevance.document_id}
                        if relevance.document_id in documents_by_id
                        else set()
                    )
                )
            elif relevance.document_id in documents_by_id:
                docs.add(relevance.document_id)
            if relevance.chunk_id in document_ids_by_chunk:
                docs.add(document_ids_by_chunk[relevance.chunk_id])
        return docs

    @staticmethod
    def has_unresolved_relevance(session: Session, query: EvaluationQuery) -> bool:
        document_ids = {
            relevance.document_id for relevance in query.relevance if relevance.document_id
        }
        filenames = {
            relevance.relevant_filename.casefold()
            for relevance in query.relevance
            if relevance.relevant_filename
        }
        chunk_ids = {relevance.chunk_id for relevance in query.relevance if relevance.chunk_id}
        current_document_ids = set(
            session.scalars(select(Document.id).where(Document.id.in_(document_ids)))
        )
        current_filenames = {
            filename.casefold()
            for filename in session.scalars(
                select(Document.original_filename).where(
                    func.lower(Document.original_filename).in_(filenames)
                )
            )
        }
        current_chunk_ids = set(
            session.scalars(select(DocumentChunk.id).where(DocumentChunk.id.in_(chunk_ids)))
        )
        for relevance in query.relevance:
            resolved_by_filename = (
                relevance.relevant_filename.casefold() in current_filenames
                if relevance.relevant_filename
                else False
            )
            resolved_by_id = relevance.document_id in current_document_ids
            resolved_by_chunk = relevance.chunk_id in current_chunk_ids
            if not (resolved_by_filename or resolved_by_id or resolved_by_chunk):
                return True
        return False

    @staticmethod
    def _out(session: Session, dataset: EvaluationDataset, include_queries: bool) -> EvalDatasetOut:
        queries = list(dataset.queries)
        out_queries = None
        if include_queries:
            out_queries = [
                EvalQueryOut(
                    id=query.id,
                    query=query.query,
                    category=query.category,
                    notes=query.notes,
                    filters=query.filters_json,
                    relevant_document_ids=[
                        relevance.document_id
                        for relevance in query.relevance
                        if relevance.document_id
                    ],
                    relevant_filenames=DatasetService._filenames_for_query(session, query),
                    relevant_chunk_ids=[
                        relevance.chunk_id for relevance in query.relevance if relevance.chunk_id
                    ],
                )
                for query in queries
            ]
        return EvalDatasetOut(
            id=dataset.id,
            name=dataset.name,
            description=dataset.description,
            created_at=dataset.created_at,
            query_count=len(queries),
            queries=out_queries,
        )

    @staticmethod
    def _filenames_for_query(session: Session, query: EvaluationQuery) -> list[str]:
        document_ids = {
            relevance.document_id for relevance in query.relevance if relevance.document_id
        }
        documents_by_id = (
            dict(
                session.execute(
                    select(Document.id, Document.original_filename).where(
                        Document.id.in_(document_ids)
                    )
                ).all()
            )
            if document_ids
            else {}
        )
        chunk_ids = {relevance.chunk_id for relevance in query.relevance if relevance.chunk_id}
        filenames_by_chunk = (
            dict(
                session.execute(
                    select(DocumentChunk.id, Document.original_filename)
                    .join(Document, Document.id == DocumentChunk.document_id)
                    .where(DocumentChunk.id.in_(chunk_ids))
                ).all()
            )
            if chunk_ids
            else {}
        )
        filenames = set()
        for relevance in query.relevance:
            if relevance.document_id:
                current_filename = documents_by_id.get(relevance.document_id)
            elif relevance.chunk_id:
                current_filename = filenames_by_chunk.get(relevance.chunk_id)
            else:
                current_filename = None
            filename = current_filename or relevance.relevant_filename
            if filename:
                filenames.add(filename)
        return sorted(filenames, key=str.casefold)
