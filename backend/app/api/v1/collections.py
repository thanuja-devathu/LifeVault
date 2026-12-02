"""Collection CRUD and membership endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Response

from app.api.deps import ContainerDep
from app.schemas.collections import (
    AssignDocuments,
    CollectionCreate,
    CollectionList,
    CollectionOut,
    CollectionPatch,
)

router = APIRouter(prefix="/collections", tags=["collections"])


@router.get("", response_model=CollectionList)
def list_collections(container: ContainerDep) -> CollectionList:
    return CollectionList(items=container.collections.list_all())


@router.post("", response_model=CollectionOut, status_code=201)
def create_collection(container: ContainerDep, body: CollectionCreate) -> CollectionOut:
    return container.collections.create(body.name, body.description)


@router.get("/{collection_id}", response_model=CollectionOut)
def get_collection(container: ContainerDep, collection_id: str) -> CollectionOut:
    return container.collections.get(collection_id)


@router.patch("/{collection_id}", response_model=CollectionOut)
def update_collection(
    container: ContainerDep, collection_id: str, body: CollectionPatch
) -> CollectionOut:
    return container.collections.update(
        collection_id, body.name, body.description, "description" in body.model_fields_set
    )


@router.delete("/{collection_id}", status_code=204)
def delete_collection(container: ContainerDep, collection_id: str) -> Response:
    container.collections.delete(collection_id)
    return Response(status_code=204)


@router.post("/{collection_id}/documents", response_model=CollectionOut)
def add_documents(
    container: ContainerDep, collection_id: str, body: AssignDocuments
) -> CollectionOut:
    return container.collections.add_documents(collection_id, body.document_ids)


@router.delete("/{collection_id}/documents/{document_id}", status_code=204)
def remove_document(container: ContainerDep, collection_id: str, document_id: str) -> Response:
    container.collections.remove_document(collection_id, document_id)
    return Response(status_code=204)
