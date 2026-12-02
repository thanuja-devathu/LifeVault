"""Builds Document Viewer content: PDF/image references, extracted text blocks or sheet windows."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import NotFoundError
from app.database.models import Document, DocumentChunk
from app.database.repositories.documents import DocumentRepository
from app.ingestion.extractors.base import ExtractionOptions
from app.ingestion.extractors.registry import IMAGE_EXTENSIONS, get_extractor
from app.schemas.common import DocumentOut, locator_model
from app.schemas.documents import ContentBlock, DocumentContent
from app.services.spreadsheet_preview import csv_preview, xlsx_preview
from app.storage.file_store import FileStore

MAX_PAGE_ROWS = 1000
MAX_TEXT_BLOCKS = 3000


class PreviewService:
    """Chooses how to preview a document: native PDF/image URL, text blocks or spreadsheet rows.

    Files are only read as data; nothing from an upload is ever executed.
    """

    def __init__(
        self, env: Settings, session_factory: sessionmaker[Session], files: FileStore
    ) -> None:
        self._env = env
        self._sessions = session_factory
        self._files = files

    def content(
        self, document_id: str, sheet: str | None, offset: int, limit: int, row: int | None
    ) -> DocumentContent:
        limit = max(1, min(limit, MAX_PAGE_ROWS))
        with self._sessions() as session:
            document = session.get(Document, document_id)
            if document is None:
                raise NotFoundError("Document not found")
            dto = DocumentRepository(session).to_out_one(document)
            path = self._files.resolve(document.stored_relative_path)
            extension = document.extension
            file_url = f"{self._env.api_prefix}/documents/{document.id}/file"
            if extension == "pdf":
                return DocumentContent(document=dto, preview="pdf", file_url=file_url)
            if extension in IMAGE_EXTENSIONS:
                return DocumentContent(
                    document=dto,
                    preview="image",
                    file_url=file_url,
                    blocks=self._indexed_blocks(session, document.id),
                )
        if extension in {"csv", "xlsx"}:
            return self._table(dto, path, extension, sheet, offset, limit, row)
        return DocumentContent(
            document=dto, preview="text", blocks=self._text_blocks(path, extension)
        )

    def _table(
        self,
        dto: DocumentOut,
        path: Path,
        extension: str,
        sheet: str | None,
        offset: int,
        limit: int,
        row: int | None,
    ) -> DocumentContent:
        max_rows = self._env.max_spreadsheet_rows
        if extension == "csv":
            sheets = csv_preview(
                path, offset=offset, limit=limit, target_row=row, max_rows=max_rows
            )
        else:
            sheets = xlsx_preview(
                path, sheet=sheet, offset=offset, limit=limit, target_row=row, max_rows=max_rows
            )
        return DocumentContent(document=dto, preview="table", sheets=sheets)

    @staticmethod
    def _indexed_blocks(session: Session, document_id: str) -> list[ContentBlock]:
        """OCR and visual descriptions of an image, read from its indexed chunks."""
        chunks = session.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
        )
        return [
            ContentBlock(locator=locator_model(chunk.source_locator_json), text=chunk.text)
            for chunk in chunks
        ]

    def _text_blocks(self, path: Path, extension: str) -> list[ContentBlock]:
        options = ExtractionOptions(
            ocr_enabled=False, max_extracted_chars=self._env.max_extracted_chars
        )
        result = get_extractor(extension).extract(path, options)
        blocks: list[ContentBlock] = []
        for section in result.sections:
            for block in section.blocks:
                heading = section.heading if block.kind == "heading" else None
                blocks.append(
                    ContentBlock(
                        locator=locator_model(block.locator.to_dict()),
                        text=block.text,
                        heading=heading,
                    )
                )
                if len(blocks) >= MAX_TEXT_BLOCKS:
                    return blocks
        return blocks
