"""Document persistence helpers and DTO mapping."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import (
    Collection,
    Document,
    DocumentChunk,
    IngestionJob,
    document_collections,
)
from app.ingestion.extractors.registry import NATIVE_PREVIEW
from app.schemas.common import CollectionRef, DocumentOut

SORTS = {
    "newest": [Document.created_at.desc(), Document.id],
    "oldest": [Document.created_at.asc(), Document.id],
    "name": [func.lower(Document.original_filename), Document.id],
    "size": [Document.file_size_bytes.desc(), Document.id],
}


@dataclass
class DocumentListQuery:
    """Filter, sort and pagination options for listing documents (``page`` is 1-based)."""

    filename_contains: str | None = None
    types: list[str] | None = None
    collection_id: str | None = None
    status: str | None = None
    ids: list[str] | None = None
    sort: str = "newest"
    page: int = 1
    page_size: int = 20


class DocumentRepository:
    """Read access to documents and their mapping to API output models, within one session."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, document_id: str) -> Document | None:
        return self.session.get(Document, document_id)

    def find_by_hash(self, sha256: str) -> Document | None:
        """Return the earliest-uploaded document with this content hash, if any."""
        return self.session.scalar(
            select(Document).where(Document.sha256 == sha256).order_by(Document.created_at).limit(1)
        )

    def list_documents(self, query: DocumentListQuery) -> tuple[list[Document], int]:
        """Return one page of documents and the total matching count; ``filename_contains`` matches filenames."""
        stmt = select(Document)
        if query.filename_contains:
            escaped = (
                query.filename_contains.replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
            )
            stmt = stmt.where(Document.original_filename.ilike(f"%{escaped}%", escape="\\"))
        if query.types:
            stmt = stmt.where(
                Document.extension.in_([extension.lower() for extension in query.types])
            )
        if query.status:
            stmt = stmt.where(Document.status == query.status)
        if query.ids:
            stmt = stmt.where(Document.id.in_(query.ids))
        if query.collection_id:
            stmt = stmt.where(
                Document.id.in_(
                    select(document_collections.c.document_id).where(
                        document_collections.c.collection_id == query.collection_id
                    )
                )
            )
        total = self.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        stmt = stmt.order_by(*SORTS.get(query.sort, SORTS["newest"]))
        stmt = stmt.offset((query.page - 1) * query.page_size).limit(query.page_size)
        return list(self.session.scalars(stmt)), int(total)

    def to_out(self, docs: Sequence[Document]) -> list[DocumentOut]:
        if not docs:
            return []
        ids = [document.id for document in docs]
        counts = dict(
            self.session.execute(
                select(DocumentChunk.document_id, func.count())
                .where(DocumentChunk.document_id.in_(ids))
                .group_by(DocumentChunk.document_id)
            ).all()
        )
        refs: dict[str, list[CollectionRef]] = {}
        for doc_id, collection_id, name in self.session.execute(
            select(document_collections.c.document_id, Collection.id, Collection.name)
            .join(Collection, Collection.id == document_collections.c.collection_id)
            .where(document_collections.c.document_id.in_(ids))
            .order_by(Collection.name)
        ):
            refs.setdefault(doc_id, []).append(CollectionRef(id=collection_id, name=name))
        job_ids: dict[str, str] = {}
        for doc_id, job_id in self.session.execute(
            select(IngestionJob.document_id, IngestionJob.id)
            .where(IngestionJob.document_id.in_(ids))
            .order_by(IngestionJob.created_at)
        ):
            if doc_id:
                job_ids[doc_id] = job_id
        return [
            self._to_dto(
                document,
                chunk_count=int(counts.get(document.id, 0)),
                collections=refs.get(document.id, []),
                job_id=job_ids.get(document.id),
            )
            for document in docs
        ]

    @staticmethod
    def _to_dto(
        doc: Document, *, chunk_count: int, collections: list[CollectionRef], job_id: str | None
    ) -> DocumentOut:
        """Build the API DTO; pydantic validates the status/summary-source literals."""
        return DocumentOut.model_validate(
            {
                "id": doc.id,
                "original_filename": doc.original_filename,
                "extension": doc.extension,
                "mime_type": doc.mime_type,
                "file_size_bytes": doc.file_size_bytes,
                "sha256": doc.sha256,
                "created_at": doc.created_at,
                "modified_at": doc.modified_at,
                "indexed_at": doc.indexed_at,
                "status": doc.status,
                "page_count": doc.page_count,
                "language": doc.language,
                "category": doc.category,
                "summary": doc.summary,
                "summary_source": doc.summary_source,
                "keywords": list(doc.keywords_json or []),
                "error_code": doc.error_code,
                "error_message": doc.error_message,
                "chunk_count": chunk_count,
                "ocr_used": doc.ocr_used,
                "warnings": list(doc.warnings_json or []),
                "collections": collections,
                "job_id": job_id,
                "can_preview_native": doc.extension in NATIVE_PREVIEW,
            }
        )

    def to_out_one(self, doc: Document) -> DocumentOut:
        return self.to_out([doc])[0]
