"""Extractor registry and upload validation (extension allow-list + magic-byte signature)."""

from __future__ import annotations

from pathlib import Path

from app.ingestion.extractors.base import Extractor
from app.ingestion.extractors.csv_extractor import CsvExtractor
from app.ingestion.extractors.docx_extractor import DocxExtractor
from app.ingestion.extractors.image_extractor import ImageExtractor
from app.ingestion.extractors.pdf_extractor import PdfExtractor
from app.ingestion.extractors.text_extractor import TextExtractor
from app.ingestion.extractors.xlsx_extractor import XlsxExtractor

MIME_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "csv": "text/csv",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

_EXTRACTORS: dict[str, Extractor] = {
    "pdf": PdfExtractor(),
    "docx": DocxExtractor(),
    "txt": TextExtractor(),
    "csv": CsvExtractor(),
    "xlsx": XlsxExtractor(),
}

IMAGE_EXTENSIONS = {"png", "jpg", "jpeg"}
NATIVE_PREVIEW = {"pdf", *IMAGE_EXTENSIONS}
ZIP_MAGIC = b"PK\x03\x04"


def get_extractor(extension: str, *, image_extractor: ImageExtractor | None = None) -> Extractor:
    if extension in IMAGE_EXTENSIONS:
        return image_extractor if image_extractor is not None else ImageExtractor()
    return _EXTRACTORS[extension]


def signature_matches(extension: str, header: bytes) -> bool:
    """Check the leading bytes against the claimed extension (never trust the browser MIME)."""
    if extension == "pdf":
        return b"%PDF-" in header[:1024]
    if extension == "png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if extension in {"jpg", "jpeg"}:
        return header.startswith(b"\xff\xd8\xff")
    if extension in {"docx", "xlsx"}:
        return header.startswith(ZIP_MAGIC)
    if extension in {"txt", "csv"}:
        return b"\x00" not in header[:4096] or header.startswith((b"\xff\xfe", b"\xfe\xff"))
    return False


def read_header(path: Path, size: int = 4096) -> bytes:
    with path.open("rb") as handle:
        return handle.read(size)
