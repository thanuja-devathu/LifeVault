"""CSV extraction: one atomic block per data row, with column headers and row numbers."""

from __future__ import annotations

import csv
import io
from pathlib import Path

from app.ingestion.extractors.base import (
    Block,
    ExtractedSection,
    ExtractionError,
    ExtractionOptions,
    ExtractionResult,
    Locator,
)
from app.ingestion.extractors.encoding import read_text_file
from app.ingestion.extractors.tabular import clean_header, row_text, sniff_dialect, stringify_cell

FIRST_DATA_ROW = 2


class CsvExtractor:
    """Extracts a CSV as one atomic block per data row; row numbers are 1-based, header is row 1."""

    def extract(self, path: Path, options: ExtractionOptions) -> ExtractionResult:
        text, warning = read_text_file(path)
        reader = csv.reader(io.StringIO(text, newline=""), sniff_dialect(text))
        header: list[str] = []
        blocks: list[Block] = []
        truncated = False
        last_row = 0
        try:
            for row_number, raw in enumerate(reader, start=1):
                last_row = row_number
                cells = [stringify_cell(cell) for cell in raw]
                if not any(cells):
                    continue
                if not header:
                    header = clean_header(cells)
                    continue
                if len(blocks) >= options.max_spreadsheet_rows:
                    truncated = True
                    break
                locator = Locator(row_start=row_number, row_end=row_number)
                blocks.append(
                    Block(row_text(header, cells), locator, atomic=True, kind="table_row")
                )
        except csv.Error as exc:
            raise ExtractionError(
                "CSV_UNREADABLE", "CSV could not be parsed; the file may be corrupt"
            ) from exc

        sections = (
            [ExtractedSection(None, blocks, FIRST_DATA_ROW, last_row, {"columns": header})]
            if blocks
            else []
        )
        result = ExtractionResult(sections=sections, truncated=truncated)
        if warning:
            result.warnings.append(warning)
        if truncated:
            result.warnings.append(f"Indexed only the first {options.max_spreadsheet_rows} rows")
        return result
