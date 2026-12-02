"""Safe text decoding with a controlled encoding fallback."""

from __future__ import annotations

from pathlib import Path

from app.ingestion.extractors.base import ExtractionError

MAX_TEXT_BYTES = 200 * 1024 * 1024
UTF16_BOMS = (b"\xff\xfe", b"\xfe\xff")


def decode_bytes(raw: bytes) -> tuple[str, str | None]:
    """Decode as UTF-8 (BOM aware), UTF-16 (BOM only), then Windows-1252, then Latin-1.

    Returns the text and a warning when a lossy fallback was needed.
    """
    try:
        return raw.decode("utf-8-sig"), None
    except UnicodeDecodeError:
        pass
    if raw.startswith(UTF16_BOMS):
        try:
            return raw.decode("utf-16"), None
        except UnicodeDecodeError:
            pass
    try:
        return raw.decode("cp1252"), "Decoded as Windows-1252 (not valid UTF-8)"
    except UnicodeDecodeError:
        return raw.decode("latin-1", errors="replace"), "Decoded as Latin-1 with replacements"


def read_text_file(path: Path) -> tuple[str, str | None]:
    if path.stat().st_size > MAX_TEXT_BYTES:
        raise ExtractionError("FILE_TOO_LARGE", "Text file is too large to index")
    return decode_bytes(path.read_bytes())
