"""Shared extraction types: source locators, blocks, sections and the extractor contract."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol


class ExtractionError(Exception):
    """Raised when a file cannot be turned into text. ``code`` is surfaced to the user."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Locator:
    """Where a passage lives inside its source file. All coordinates are 1-based."""

    page_number: int | None = None
    sheet_name: str | None = None
    row_start: int | None = None
    row_end: int | None = None
    heading: str | None = None
    paragraph_start: int | None = None
    paragraph_end: int | None = None
    line_start: int | None = None
    line_end: int | None = None
    ocr: bool = False

    def merged(self, other: Locator) -> Locator:
        """Return a locator spanning both: widest row/line/paragraph ranges, first non-empty names."""

        def lo(first_value: int | None, second_value: int | None) -> int | None:
            vals = [value for value in (first_value, second_value) if value is not None]
            return min(vals) if vals else None

        def hi(first_value: int | None, second_value: int | None) -> int | None:
            vals = [value for value in (first_value, second_value) if value is not None]
            return max(vals) if vals else None

        return Locator(
            page_number=self.page_number if self.page_number is not None else other.page_number,
            sheet_name=self.sheet_name or other.sheet_name,
            row_start=lo(self.row_start, other.row_start),
            row_end=hi(self.row_end, other.row_end),
            heading=self.heading or other.heading,
            paragraph_start=lo(self.paragraph_start, other.paragraph_start),
            paragraph_end=hi(self.paragraph_end, other.paragraph_end),
            line_start=lo(self.line_start, other.line_start),
            line_end=hi(self.line_end, other.line_end),
            ocr=self.ocr or other.ocr,
        )

    def label(self) -> str:
        """Human-readable position such as ``Page 4``, ``Sheet1 · rows 2–6`` or ``Image (OCR)``."""
        parts: list[str] = []
        if self.page_number is not None:
            parts.append(f"Page {self.page_number}")
        if self.sheet_name:
            rows = _range("row", self.row_start, self.row_end)
            parts.append(f"{self.sheet_name} · {rows}" if rows else self.sheet_name)
        elif self.row_start is not None:
            parts.append(_range("row", self.row_start, self.row_end).capitalize())
        if self.heading and self.page_number is None and not self.sheet_name:
            parts.append(f"Section: {self.heading}")
        if self.line_start is not None:
            parts.append(_range("line", self.line_start, self.line_end).capitalize())
        elif self.paragraph_start is not None and not parts:
            parts.append(_range("paragraph", self.paragraph_start, self.paragraph_end).capitalize())
        label = " · ".join(parts) if parts else "Document"
        return f"{label} (OCR)" if self.ocr else label

    def to_dict(self) -> dict[str, Any]:
        """Serialise to the ``SourceLocator`` API shape, including the computed ``label``."""
        return {
            "label": self.label(),
            "page_number": self.page_number,
            "sheet_name": self.sheet_name,
            "row_start": self.row_start,
            "row_end": self.row_end,
            "heading": self.heading,
            "paragraph_start": self.paragraph_start,
            "paragraph_end": self.paragraph_end,
            "line_start": self.line_start,
            "line_end": self.line_end,
            "ocr": self.ocr,
        }

    @classmethod
    def from_dict(cls, values: dict[str, Any]) -> Locator:
        """Rebuild a locator from stored JSON, ignoring unknown keys such as ``label``."""
        names = cls.__dataclass_fields__.keys()
        return cls(
            **{
                field_name: field_value
                for field_name, field_value in values.items()
                if field_name in names
            }
        )


def _range(noun: str, start: int | None, end: int | None) -> str:
    if start is None:
        return ""
    if end is None or end == start:
        return f"{noun} {start}"
    return f"{noun}s {start}–{end}"


@dataclass
class Block:
    """Smallest unit of extracted content (paragraph, table row, OCR paragraph)."""

    text: str
    locator: Locator
    atomic: bool = False  # table rows: avoid splitting
    kind: str = "paragraph"
    # Offset into the document's concatenated text; assigned by the chunker, not by extractors.
    char_start: int = 0


@dataclass
class ExtractedSection:
    """A heading-delimited group of blocks; ``source_start``/``source_end`` bound it in the file."""

    heading: str | None
    blocks: list[Block]
    source_start: int | None = None
    source_end: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ExtractionResult:
    """Text extracted from one file, plus flags for OCR use, truncation and non-fatal warnings."""

    sections: list[ExtractedSection]
    page_count: int | None = None
    ocr_used: bool = False
    truncated: bool = False
    warnings: list[str] = field(default_factory=list)

    @property
    def total_chars(self) -> int:
        return sum(len(block.text) for section in self.sections for block in section.blocks)


@dataclass(frozen=True)
class ExtractionOptions:
    """OCR settings and safety limits that bound the work an extractor may do on one file."""

    ocr_enabled: bool = True
    ocr_languages: str = "eng"
    max_spreadsheet_rows: int = 50_000
    max_pdf_pages: int = 2_000
    max_extracted_chars: int = 20_000_000


class Extractor(Protocol):
    """Turns one file into text sections with source locators.

    Implementations only read the file as data and must never execute its content. They raise
    ``ExtractionError`` for unreadable or unsupported files and should honour ``options`` limits,
    setting ``truncated`` when they stop early.
    """

    def extract(self, path: Path, options: ExtractionOptions) -> ExtractionResult: ...
