"""PDF extraction with PyMuPDF; OCR (Tesseract) is used per page when no text layer exists."""

from __future__ import annotations

import io
from pathlib import Path

import pymupdf
from PIL import Image

from app.core.logging import get_logger
from app.ingestion.extractors.base import (
    Block,
    ExtractedSection,
    ExtractionError,
    ExtractionOptions,
    ExtractionResult,
    Locator,
)
from app.ingestion.normalization import collapse_whitespace, normalize_text
from app.ingestion.ocr import ocr_image, tesseract_available

log = get_logger("extract.pdf")

MIN_TEXT_CHARS = 20
OCR_DPI = 200


class PdfExtractor:
    """Extracts one section per PDF page, falling back to OCR for pages with no text layer.

    Encrypted PDFs are rejected; extraction stops at ``max_pdf_pages`` or ``max_extracted_chars``.
    """

    def extract(self, path: Path, options: ExtractionOptions) -> ExtractionResult:
        try:
            doc = pymupdf.open(path)
        except Exception as exc:  # PyMuPDF raises several error types for corrupt files
            raise ExtractionError(
                "PDF_UNREADABLE", "PDF could not be opened; the file may be corrupt"
            ) from exc
        with doc:
            if doc.needs_pass:
                raise ExtractionError("PDF_ENCRYPTED", "Password-protected PDFs are not supported")
            result = ExtractionResult(sections=[], page_count=doc.page_count)
            ocr_ok = options.ocr_enabled and tesseract_available()
            if options.ocr_enabled and not ocr_ok:
                result.warnings.append("Tesseract is not installed; scanned pages were skipped")
            total_chars = 0
            for page_index in range(doc.page_count):
                if page_index >= options.max_pdf_pages:
                    result.truncated = True
                    result.warnings.append(f"Stopped after {options.max_pdf_pages} pages")
                    break
                page = doc.load_page(page_index)
                section = self._extract_page(page, page_index + 1, options, ocr_ok, result)
                if section.blocks:
                    result.sections.append(section)
                    total_chars += sum(len(block.text) for block in section.blocks)
                if total_chars > options.max_extracted_chars:
                    result.truncated = True
                    result.warnings.append("Stopped: extracted text limit reached")
                    break
        return result

    def _extract_page(
        self,
        page: pymupdf.Page,
        number: int,
        options: ExtractionOptions,
        ocr_ok: bool,
        result: ExtractionResult,
    ) -> ExtractedSection:
        paragraphs = self._text_paragraphs(page)
        ocr = False
        if sum(len(paragraph) for paragraph in paragraphs) < MIN_TEXT_CHARS and ocr_ok:
            paragraphs = self._ocr_paragraphs(page, number, options)
            ocr = bool(paragraphs)
            result.ocr_used = result.ocr_used or ocr
        heading = f"Page {number}"
        blocks = [
            Block(
                text=text,
                locator=Locator(
                    page_number=number,
                    heading=heading,
                    paragraph_start=i,
                    paragraph_end=i,
                    ocr=ocr,
                ),
            )
            for i, text in enumerate(paragraphs, start=1)
        ]
        return ExtractedSection(heading, blocks, source_start=number, source_end=number)

    @staticmethod
    def _text_paragraphs(page: pymupdf.Page) -> list[str]:
        out: list[str] = []
        for block in page.get_text("blocks", sort=True):
            if len(block) > 6 and block[6] != 0:  # skip image blocks
                continue
            text = collapse_whitespace(str(block[4]))
            if text:
                out.append(text)
        return out

    @staticmethod
    def _ocr_paragraphs(page: pymupdf.Page, number: int, options: ExtractionOptions) -> list[str]:
        pixmap = page.get_pixmap(dpi=OCR_DPI)
        image = Image.open(io.BytesIO(pixmap.tobytes("png")))
        try:
            result = ocr_image(image, options.ocr_languages)
        except Exception as exc:  # pytesseract wraps subprocess failures in various types
            log.warning(
                "OCR failed on PDF page %d (languages=%s): %s: %s",
                number,
                options.ocr_languages,
                type(exc).__name__,
                exc,
            )
            return []
        return [
            normalize_text(paragraph)
            for paragraph in result.paragraphs
            if normalize_text(paragraph)
        ]
