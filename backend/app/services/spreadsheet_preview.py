"""Spreadsheet (CSV/XLSX) preview: header detection and a window of rows around a target row."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable
from pathlib import Path

from openpyxl import load_workbook

from app.core.errors import ValidationFailed
from app.ingestion.extractors.encoding import read_text_file
from app.ingestion.extractors.tabular import clean_header, sniff_dialect, stringify_cell
from app.schemas.documents import SheetPreview, SheetRow

CSV_SHEET_NAME = "CSV"
NumberedRow = tuple[int, list[str]]


def build_sheet_preview(
    name: str,
    rows: Iterable[NumberedRow],
    *,
    offset: int,
    limit: int,
    target_row: int | None,
    max_rows: int,
) -> SheetPreview:
    """First non-empty row is the header; the rest are data rows (keeping their sheet row numbers).

    When ``target_row`` is given the window is centred on it, overriding ``offset``.
    """
    header: list[str] = []
    numbered_rows: list[NumberedRow] = []
    for number, cells in rows:
        if not any(cells):
            continue
        if not header:
            header = clean_header(cells)
            continue
        numbered_rows.append((number, cells))
        if len(numbered_rows) >= max_rows:
            break
    if target_row is not None:
        index = next((i for i, (number, _) in enumerate(numbered_rows) if number >= target_row), 0)
        offset = max(0, index - limit // 2)
    width = len(header)
    window = numbered_rows[offset : offset + limit]
    return SheetPreview(
        name=name,
        columns=header,
        rows=[
            SheetRow(row_number=number, cells=(cells + [""] * width)[: max(width, len(cells))])
            for number, cells in window
        ],
        total_rows=len(numbered_rows),
        offset=offset,
        truncated=offset + limit < len(numbered_rows),
    )


def csv_preview(
    path: Path, *, offset: int, limit: int, target_row: int | None, max_rows: int
) -> list[SheetPreview]:
    text, _ = read_text_file(path)
    reader = csv.reader(io.StringIO(text, newline=""), sniff_dialect(text))
    rows = (
        (row_number, [stringify_cell(cell) for cell in cells])
        for row_number, cells in enumerate(reader, start=1)
    )
    return [
        build_sheet_preview(
            CSV_SHEET_NAME,
            rows,
            offset=offset,
            limit=limit,
            target_row=target_row,
            max_rows=max_rows,
        )
    ]


def xlsx_preview(
    path: Path,
    *,
    sheet: str | None,
    offset: int,
    limit: int,
    target_row: int | None,
    max_rows: int,
) -> list[SheetPreview]:
    """All sheet names are returned; only the selected sheet carries rows."""
    workbook = load_workbook(str(path), read_only=True, data_only=True)
    try:
        names = workbook.sheetnames
        if sheet is not None and sheet not in names:
            raise ValidationFailed(f"Sheet '{sheet}' not found")
        selected = sheet or (names[0] if names else None)
        previews: list[SheetPreview] = []
        for name in names:
            if name != selected:
                previews.append(
                    SheetPreview(
                        name=name, columns=[], rows=[], total_rows=0, offset=0, truncated=False
                    )
                )
                continue
            rows = (
                (row_number, [stringify_cell(cell) for cell in cells])
                for row_number, cells in enumerate(
                    workbook[name].iter_rows(values_only=True), start=1
                )
            )
            previews.append(
                build_sheet_preview(
                    name, rows, offset=offset, limit=limit, target_row=target_row, max_rows=max_rows
                )
            )
        return previews
    finally:
        workbook.close()
