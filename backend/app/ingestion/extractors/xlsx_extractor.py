"""XLSX extraction preserving sheet name, row number and column headers (openpyxl read-only)."""

from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from app.ingestion.extractors.base import (
    Block,
    ExtractedSection,
    ExtractionError,
    ExtractionOptions,
    ExtractionResult,
    Locator,
)
from app.ingestion.extractors.tabular import clean_header, row_text, stringify_cell


class XlsxExtractor:
    """Extracts each worksheet as a section of atomic row blocks, using cached values not formulas."""

    def extract(self, path: Path, options: ExtractionOptions) -> ExtractionResult:
        try:
            workbook = load_workbook(str(path), read_only=True, data_only=True)
        except Exception as exc:  # openpyxl raises zipfile/XML/KeyError variants
            raise ExtractionError(
                "XLSX_UNREADABLE", "XLSX could not be opened; the file may be corrupt"
            ) from exc
        sections: list[ExtractedSection] = []
        result = ExtractionResult(sections=sections)
        try:
            for sheet in workbook.worksheets:
                section = self._sheet_section(sheet, options, result)
                if section.blocks:
                    sections.append(section)
        finally:
            workbook.close()
        return result

    @staticmethod
    def _sheet_section(
        sheet: Worksheet, options: ExtractionOptions, result: ExtractionResult
    ) -> ExtractedSection:
        header: list[str] = []
        blocks: list[Block] = []
        first_row = last_row = None
        for row_no, raw in enumerate(sheet.iter_rows(values_only=True), start=1):
            cells = [stringify_cell(cell) for cell in raw]
            if not any(cells):
                continue
            if not header:
                header = clean_header(cells)
                continue
            if len(blocks) >= options.max_spreadsheet_rows:
                result.truncated = True
                result.warnings.append(
                    f"Sheet '{sheet.title}': indexed only the first {options.max_spreadsheet_rows} rows"
                )
                break
            first_row = first_row or row_no
            last_row = row_no
            blocks.append(
                Block(
                    row_text(header, cells),
                    Locator(
                        sheet_name=sheet.title,
                        heading=sheet.title,
                        row_start=row_no,
                        row_end=row_no,
                    ),
                    atomic=True,
                    kind="table_row",
                )
            )
        return ExtractedSection(
            heading=sheet.title,
            blocks=blocks,
            source_start=first_row,
            source_end=last_row,
            metadata={"sheet": sheet.title, "columns": header},
        )
