"""Document endpoints: upload, list, preview, download, rename, re-index and delete."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, File, Query, Response, UploadFile
from fastapi.responses import FileResponse

from app.api.deps import ContainerDep
from app.core.errors import UnsupportedFileType
from app.database.repositories.documents import DocumentListQuery
from app.schemas.common import DocumentOut, Page
from app.schemas.documents import (
    BulkDeleteRequest,
    BulkDeleteResponse,
    DocumentContent,
    DocumentMatches,
    DocumentRename,
    RebuildResponse,
    UploadResponse,
)
from app.services.upload_service import IncomingFile

router = APIRouter(tags=["documents"])

INLINE_EXTENSIONS = frozenset({"pdf", "png", "jpg", "jpeg"})


def _csv(value: str | None) -> list[str] | None:
    return [part for part in (value or "").split(",") if part] or None


@router.post("/documents", response_model=UploadResponse)
def upload_documents(
    container: ContainerDep,
    files: Annotated[list[UploadFile], File(description="One or more files")],
    duplicate_policy: Literal["skip", "replace"] = "skip",
    collection_id: str | None = None,
) -> UploadResponse:
    incoming = [
        IncomingFile(uploaded_file.filename or "file", uploaded_file.file)
        for uploaded_file in files
    ]
    return UploadResponse(items=container.uploads.upload(incoming, duplicate_policy, collection_id))


@router.get("/documents", response_model=Page[DocumentOut])
def list_documents(
    container: ContainerDep,
    filename_query: Annotated[str | None, Query(alias="q")] = None,
    types: str | None = None,
    collection_id: str | None = None,
    status: str | None = None,
    ids: str | None = None,
    sort: Literal["newest", "oldest", "name", "size"] = "newest",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[DocumentOut]:
    query = DocumentListQuery(
        filename_contains=filename_query.strip() if filename_query else None,
        types=_csv(types),
        collection_id=collection_id,
        status=status,
        ids=_csv(ids),
        sort=sort,
        page=page,
        page_size=page_size,
    )
    return container.documents.list_page(query)


@router.post("/documents/bulk-delete", response_model=BulkDeleteResponse)
def bulk_delete(container: ContainerDep, body: BulkDeleteRequest) -> BulkDeleteResponse:
    return BulkDeleteResponse(deleted=container.documents.bulk_delete(body.ids))


@router.get("/documents/{document_id}", response_model=DocumentOut)
def get_document(container: ContainerDep, document_id: str) -> DocumentOut:
    return container.documents.get(document_id)


@router.patch("/documents/{document_id}", response_model=DocumentOut)
def rename_document(container: ContainerDep, document_id: str, body: DocumentRename) -> DocumentOut:
    return container.documents.rename(document_id, body.display_name)


@router.get("/documents/{document_id}/content", response_model=DocumentContent)
def document_content(
    container: ContainerDep,
    document_id: str,
    sheet: str | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=1000)] = 200,
    row: Annotated[int | None, Query(ge=1)] = None,
) -> DocumentContent:
    return container.previews.content(document_id, sheet, offset, limit, row)


@router.get("/documents/{document_id}/matches", response_model=DocumentMatches)
def document_matches(
    container: ContainerDep,
    document_id: str,
    search_text: Annotated[str, Query(alias="q", min_length=1, max_length=500)],
) -> DocumentMatches:
    container.documents.get(document_id)  # 404 for unknown documents
    mode = container.settings.get("general", "default_search_mode")
    return DocumentMatches(
        items=container.file_search.document_matches(document_id, search_text, mode)
    )


@router.get("/documents/{document_id}/file")
def inline_file(container: ContainerDep, document_id: str) -> FileResponse:
    original = container.documents.original_file(document_id)
    if original.extension not in INLINE_EXTENSIONS:
        raise UnsupportedFileType("Inline preview is only available for PDF and images")
    return _file_response(original.path, original.filename, original.mime_type, "inline")


@router.get("/documents/{document_id}/download")
def download_file(container: ContainerDep, document_id: str) -> FileResponse:
    original = container.documents.original_file(document_id)
    return _file_response(original.path, original.filename, original.mime_type, "attachment")


def _file_response(
    path: Path, filename: str, mime_type: str, disposition: Literal["inline", "attachment"]
) -> FileResponse:
    return FileResponse(
        path, media_type=mime_type, filename=filename, content_disposition_type=disposition
    )


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(container: ContainerDep, document_id: str) -> Response:
    container.documents.delete(document_id)
    return Response(status_code=204)


@router.post("/documents/{document_id}/reindex", response_model=DocumentOut)
def reindex_document(container: ContainerDep, document_id: str) -> DocumentOut:
    return container.documents.reindex(document_id)


@router.post("/index/rebuild", response_model=RebuildResponse)
def rebuild_index(container: ContainerDep) -> RebuildResponse:
    return RebuildResponse(queued=container.documents.rebuild_all())
