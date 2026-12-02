"""Helpers shared by the CSV and XLSX extractors and the spreadsheet preview."""

from __future__ import annotations

import csv
from datetime import date, datetime
from typing import Any

from app.ingestion.normalization import collapse_whitespace

SNIFF_SAMPLE_CHARS = 8192
CSV_DELIMITERS = ",;\t|"


def sniff_dialect(text: str) -> type[csv.Dialect]:
    """Detect the CSV delimiter from a sample, defaulting to comma-separated Excel style."""
    try:
        return csv.Sniffer().sniff(text[:SNIFF_SAMPLE_CHARS], delimiters=CSV_DELIMITERS)
    except csv.Error:
        return csv.excel


def stringify_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, datetime | date):
        return value.isoformat()
    return collapse_whitespace(str(value))


def clean_header(row: list[str]) -> list[str]:
    """Replace empty header cells with positional names so every column stays addressable."""
    return [name if name else f"col_{i + 1}" for i, name in enumerate(row)]


def row_text(header: list[str], cells: list[str]) -> str:
    """Render a row as ``column: value; column: value`` so retrieval keeps column context."""
    parts = []
    for i, value in enumerate(cells):
        if not value:
            continue
        name = header[i] if i < len(header) and header[i] else f"col_{i + 1}"
        parts.append(f"{name}: {value}")
    return "; ".join(parts)
