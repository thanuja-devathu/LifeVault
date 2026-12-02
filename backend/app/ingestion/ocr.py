"""Tesseract OCR adapter (local only)."""

from __future__ import annotations

import shutil
from dataclasses import dataclass

from PIL import Image, ImageOps

from app.core.logging import get_logger

log = get_logger("ocr")


@dataclass(frozen=True)
class OcrResult:
    """OCR output: non-empty paragraphs in reading order and mean word confidence (0-100)."""

    paragraphs: list[str]
    mean_confidence: float | None


def tesseract_available() -> bool:
    return shutil.which("tesseract") is not None


def tesseract_languages() -> list[str]:
    if not tesseract_available():
        return []
    try:
        import pytesseract

        return sorted(pytesseract.get_languages(config=""))
    except Exception as error:  # pytesseract raises several unrelated types when the binary fails
        log.warning("Could not list Tesseract languages: %s: %s", type(error).__name__, error)
        return []


def ocr_image(image: Image.Image, languages: str) -> OcrResult:
    """Run OCR and rebuild paragraph text from Tesseract's block/paragraph/line structure."""
    import pytesseract
    from pytesseract import Output

    prepared = ImageOps.exif_transpose(image).convert("RGB")
    ocr_table = pytesseract.image_to_data(prepared, lang=languages, output_type=Output.DICT)
    paragraphs: dict[tuple[int, int], dict[int, list[str]]] = {}
    confidences: list[float] = []
    for i, word in enumerate(ocr_table["text"]):
        word = (word or "").strip()
        try:
            conf = float(ocr_table["conf"][i])
        except (TypeError, ValueError):
            conf = -1.0
        if not word or conf < 0:
            continue
        confidences.append(conf)
        key = (int(ocr_table["block_num"][i]), int(ocr_table["par_num"][i]))
        paragraphs.setdefault(key, {}).setdefault(int(ocr_table["line_num"][i]), []).append(word)
    ordered = [
        " ".join(" ".join(words) for _, words in sorted(lines.items()))
        for _, lines in sorted(paragraphs.items())
    ]
    mean = sum(confidences) / len(confidences) if confidences else None
    return OcrResult([paragraph for paragraph in ordered if paragraph.strip()], mean)
