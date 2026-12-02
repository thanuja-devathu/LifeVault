"""DOCX extraction: headings, paragraphs and tables in document order (python-docx)."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.ingestion.extractors.base import (
    Block,
    ExtractedSection,
    ExtractionError,
    ExtractionOptions,
    ExtractionResult,
    Locator,
)
from app.ingestion.normalization import collapse_whitespace

W_P = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"
W_TBL = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tbl"


def _is_heading(paragraph: Paragraph) -> bool:
    style = (paragraph.style.name if paragraph.style is not None else "") or ""
    return style.lower().startswith(("heading", "title"))


class DocxExtractor:
    """Reads a DOCX with python-docx, grouping paragraphs and tables under their headings.

    Only parses the document XML as data; embedded macros or objects are never run.
    """

    def extract(self, path: Path, options: ExtractionOptions) -> ExtractionResult:
        try:
            doc = Document(str(path))
        except Exception as exc:  # python-docx raises zipfile/KeyError/XML errors
            raise ExtractionError(
                "DOCX_UNREADABLE", "DOCX could not be opened; the file may be corrupt"
            ) from exc

        sections: list[ExtractedSection] = []
        current = ExtractedSection(heading=None, blocks=[])
        paragraph_no = 0
        table_no = 0
        total = 0

        def flush() -> None:
            nonlocal current
            if current.blocks:
                sections.append(current)
            current = ExtractedSection(heading=None, blocks=[])

        for element in doc.element.body.iterchildren():
            if element.tag == W_P:
                paragraph = Paragraph(element, doc)
                text = collapse_whitespace(paragraph.text)
                if not text:
                    continue
                paragraph_no += 1
                if _is_heading(paragraph):
                    flush()
                    current = ExtractedSection(heading=text, blocks=[], source_start=paragraph_no)
                    current.blocks.append(
                        Block(
                            text,
                            Locator(
                                heading=text,
                                paragraph_start=paragraph_no,
                                paragraph_end=paragraph_no,
                            ),
                            kind="heading",
                        )
                    )
                else:
                    current.blocks.append(
                        Block(
                            text,
                            Locator(
                                heading=current.heading,
                                paragraph_start=paragraph_no,
                                paragraph_end=paragraph_no,
                            ),
                        )
                    )
                current.source_end = paragraph_no
                total += len(text)
            elif element.tag == W_TBL:
                table_no += 1
                rows = self._table_blocks(Table(element, doc), table_no, current.heading)
                current.blocks.extend(rows)
                total += sum(len(block.text) for block in rows)
            if total > options.max_extracted_chars:
                break
        flush()
        return ExtractionResult(sections=sections, truncated=total > options.max_extracted_chars)

    @staticmethod
    def _table_blocks(table: Table, number: int, heading: str | None) -> list[Block]:
        rows = [[collapse_whitespace(cell.text) for cell in row.cells] for row in table.rows]
        rows = [row_values for row_values in rows if any(row_values)]
        if not rows:
            return []
        header = rows[0] if len(rows) > 1 else None
        body = rows[1:] if header else rows
        start_index = 2 if header else 1
        blocks: list[Block] = []
        for offset, row in enumerate(body):
            if header:
                cells = [
                    f"{column_header or f'col_{i + 1}'}: {cell_text}"
                    for i, (column_header, cell_text) in enumerate(zip(header, row, strict=False))
                    if cell_text
                ]
            else:
                cells = [cell_text for cell_text in row if cell_text]
            if not cells:
                continue
            row_no = start_index + offset
            blocks.append(
                Block(
                    text="; ".join(cells),
                    locator=Locator(
                        sheet_name=f"Table {number}",
                        row_start=row_no,
                        row_end=row_no,
                        heading=heading,
                    ),
                    atomic=True,
                    kind="table_row",
                )
            )
        return blocks
