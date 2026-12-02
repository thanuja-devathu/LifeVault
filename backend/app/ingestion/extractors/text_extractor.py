"""Plain-text extraction: paragraphs split on blank lines, with line-number locators."""

from __future__ import annotations

from pathlib import Path

from app.ingestion.extractors.base import (
    Block,
    ExtractedSection,
    ExtractionOptions,
    ExtractionResult,
    Locator,
)
from app.ingestion.extractors.encoding import read_text_file
from app.ingestion.normalization import collapse_whitespace


class TextExtractor:
    """Extracts plain ``.txt`` files as paragraphs with 1-based line-number locators."""

    def extract(self, path: Path, options: ExtractionOptions) -> ExtractionResult:
        text, warning = read_text_file(path)
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        blocks: list[Block] = []
        buffer: list[str] = []
        start_line = 1
        paragraph_no = 0
        total = 0

        def flush(end_line: int) -> None:
            nonlocal paragraph_no, total
            if not buffer:
                return
            content = collapse_whitespace(" ".join(buffer))
            if content:
                paragraph_no += 1
                total += len(content)
                blocks.append(
                    Block(
                        content,
                        Locator(
                            paragraph_start=paragraph_no,
                            paragraph_end=paragraph_no,
                            line_start=start_line,
                            line_end=end_line,
                        ),
                    )
                )
            buffer.clear()

        lines = text.split("\n")
        for number, line in enumerate(lines, start=1):
            if line.strip():
                if not buffer:
                    start_line = number
                buffer.append(line.strip())
            else:
                flush(number - 1)
            if total > options.max_extracted_chars:
                break
        flush(len(lines))
        result = ExtractionResult(
            sections=[ExtractedSection(None, blocks, 1, len(lines))] if blocks else [],
            truncated=total > options.max_extracted_chars,
        )
        if warning:
            result.warnings.append(warning)
        return result
