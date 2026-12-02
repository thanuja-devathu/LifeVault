"""Collections: CRUD and membership. Deleting a collection never deletes its files."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import ConflictError, NotFoundError
from app.database.base import utcnow
from app.database.models import Collection, Document, document_collections
from app.schemas.collections import CollectionOut


class CollectionService:
    """Creates, renames and deletes collections and manages which documents belong to them.

    Name uniqueness is case-insensitive (``name_key``). Removing a collection or a membership
    never deletes the documents themselves.
    """

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sessions = session_factory

    def list_all(self) -> list[CollectionOut]:
        with self._sessions() as session:
            counts: dict[str, int] = dict(
                session.execute(
                    select(document_collections.c.collection_id, func.count()).group_by(
                        document_collections.c.collection_id
                    )
                ).all()
            )
            rows = session.scalars(select(Collection).order_by(func.lower(Collection.name)))
            return [self._out(collection, int(counts.get(collection.id, 0))) for collection in rows]

    def get(self, collection_id: str) -> CollectionOut:
        with self._sessions() as session:
            return self._out_one(session, self._require(session, collection_id))

    def create(self, name: str, description: str | None) -> CollectionOut:
        clean = " ".join(name.split())
        with self._sessions() as session:
            collection = Collection(
                name=clean, name_key=clean.lower(), description=(description or "").strip() or None
            )
            session.add(collection)
            try:
                session.commit()
            except IntegrityError as exc:
                session.rollback()
                raise ConflictError(f"A collection named '{clean}' already exists") from exc
            return self._out(collection, 0)

    def update(
        self, collection_id: str, name: str | None, description: str | None, set_description: bool
    ) -> CollectionOut:
        with self._sessions() as session:
            collection = self._require(session, collection_id)
            if name is not None:
                clean = " ".join(name.split())
                collection.name, collection.name_key = clean, clean.lower()
            if set_description:
                collection.description = (description or "").strip() or None
            collection.updated_at = utcnow()
            try:
                session.commit()
            except IntegrityError as exc:
                session.rollback()
                raise ConflictError("A collection with that name already exists") from exc
            return self._out_one(session, collection)

    def delete(self, collection_id: str) -> None:
        with self._sessions() as session:
            collection = self._require(session, collection_id)
            session.execute(
                document_collections.delete().where(
                    document_collections.c.collection_id == collection_id
                )
            )
            session.delete(collection)
            session.commit()

    def add_documents(self, collection_id: str, document_ids: list[str]) -> CollectionOut:
        with self._sessions() as session:
            collection = self._require(session, collection_id)
            existing_docs = set(
                session.scalars(select(Document.id).where(Document.id.in_(document_ids)))
            )
            missing = set(document_ids) - existing_docs
            if missing:
                raise NotFoundError(f"{len(missing)} document(s) not found")
            already = set(
                session.scalars(
                    select(document_collections.c.document_id).where(
                        document_collections.c.collection_id == collection_id,
                        document_collections.c.document_id.in_(document_ids),
                    )
                )
            )
            for doc_id in dict.fromkeys(document_ids):
                if doc_id not in already:
                    session.execute(
                        document_collections.insert().values(
                            document_id=doc_id, collection_id=collection_id
                        )
                    )
            collection.updated_at = utcnow()
            session.commit()
            return self._out_one(session, collection)

    def remove_document(self, collection_id: str, document_id: str) -> None:
        with self._sessions() as session:
            self._require(session, collection_id)
            session.execute(
                document_collections.delete().where(
                    document_collections.c.collection_id == collection_id,
                    document_collections.c.document_id == document_id,
                )
            )
            session.commit()

    @staticmethod
    def _require(session: Session, collection_id: str) -> Collection:
        collection = session.get(Collection, collection_id)
        if collection is None:
            raise NotFoundError("Collection not found")
        return collection

    def _out_one(self, session: Session, collection: Collection) -> CollectionOut:
        count = session.scalar(
            select(func.count())
            .select_from(document_collections)
            .where(document_collections.c.collection_id == collection.id)
        )
        return self._out(collection, int(count or 0))

    @staticmethod
    def _out(collection: Collection, count: int) -> CollectionOut:
        return CollectionOut(
            id=collection.id,
            name=collection.name,
            description=collection.description,
            file_count=count,
            created_at=collection.created_at,
            updated_at=collection.updated_at,
        )
