"""Extract written text and visual descriptions as separate image passages."""

from __future__ import annotations

from pathlib import Path

from PIL import Image
from pytesseract import TesseractError

from app.ingestion.extractors.base import (
    Block,
    ExtractedSection,
    ExtractionError,
    ExtractionOptions,
    ExtractionResult,
    Locator,
)
from app.ingestion.image_description import ImageDescriber, ImageDescriptionUnavailable
from app.ingestion.normalization import normalize_text
from app.ingestion.ocr import ocr_image, tesseract_available


class ImageExtractor:
    def __init__(self, describer: ImageDescriber | None = None) -> None:
        self._describer = describer

    def extract(self, path: Path, options: ExtractionOptions) -> ExtractionResult:
        try:
            with Image.open(path) as image:
                image.load()
                return self._extract_image(image, options)
        except (OSError, Image.DecompressionBombError) as exc:
            raise ExtractionError("IMAGE_UNREADABLE", "File is not a readable image") from exc

    def _extract_image(self, image: Image.Image, options: ExtractionOptions) -> ExtractionResult:
        out = ExtractionResult(sections=[])
        self._extract_ocr(image, options, out)
        if self._describer is not None:
            try:
                description = self._describer.describe(image)
            except ImageDescriptionUnavailable as exc:
                out.warnings.append(f"Visual content not indexed: {exc}")
            else:
                heading = "AI-generated image description"
                out.sections.append(
                    ExtractedSection(heading, [Block(description, Locator(heading=heading))])
                )
        if self._describer is not None and not out.total_chars:
            reason = " ".join(out.warnings)
            raise ExtractionError("NO_IMAGE_CONTENT", f"No searchable image content. {reason}")
        return out

    @staticmethod
    def _extract_ocr(image: Image.Image, options: ExtractionOptions, out: ExtractionResult) -> None:
        if not options.ocr_enabled:
            out.warnings.append("Image OCR is disabled")
            return
        if not tesseract_available():
            out.warnings.append("Image OCR unavailable: Tesseract is not installed")
            return
        try:
            result = ocr_image(image, options.ocr_languages)
        except (TesseractError, OSError):
            out.warnings.append("Image OCR failed; check the configured Tesseract languages")
            return
        paragraphs = [
            normalized
            for paragraph in result.paragraphs
            if (normalized := normalize_text(paragraph))
        ]
        blocks = [
            Block(
                paragraph,
                Locator(paragraph_start=i, paragraph_end=i, ocr=True),
            )
            for i, paragraph in enumerate(paragraphs, start=1)
        ]
        if blocks:
            out.ocr_used = True
            out.sections.append(
                ExtractedSection(
                    None,
                    blocks,
                    metadata={"ocr_confidence": result.mean_confidence},
                )
            )
        else:
            out.warnings.append("OCR found no readable image text")
        if result.mean_confidence is not None and result.mean_confidence < 50:
            out.warnings.append(f"Low OCR confidence ({result.mean_confidence:.0f}/100)")
