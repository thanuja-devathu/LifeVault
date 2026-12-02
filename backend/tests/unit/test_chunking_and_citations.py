from __future__ import annotations

from app.ingestion.chunking.chunker import chunk_sections, estimate_tokens
from app.ingestion.extractors.base import Block, ExtractedSection, Locator
from app.question_answering.citation_validator import validate_citations


def _section(texts: list[str], atomic: bool = False, page: int = 1) -> ExtractedSection:
    blocks = [
        Block(text, Locator(page_number=page, paragraph_start=i, paragraph_end=i), atomic=atomic)
        for i, text in enumerate(texts, start=1)
    ]
    return ExtractedSection(f"Page {page}", blocks)


def test_chunks_respect_target_and_overlap() -> None:
    paragraphs = [" ".join(f"word{i}_{j}" for j in range(40)) + "." for i in range(12)]
    chunks = chunk_sections([_section(paragraphs)], target=100, overlap=45)
    assert len(chunks) > 3
    assert all(chunk.token_count <= 100 + 5 for chunk in chunks)
    assert all(chunk.locator.page_number == 1 for chunk in chunks)
    # overlap: consecutive chunks share a paragraph
    assert set(chunks[0].text.split("\n")) & set(chunks[1].text.split("\n"))
    assert [chunk.index for chunk in chunks] == list(range(len(chunks)))


def test_chunks_never_cross_sections_and_keep_row_ranges() -> None:
    rows = [
        Block(
            f"Name: n{i}; City: c{i}",
            Locator(sheet_name="S", row_start=i + 2, row_end=i + 2),
            atomic=True,
        )
        for i in range(30)
    ]
    sections = [ExtractedSection("S", rows), _section(["Another page text."], page=2)]
    chunks = chunk_sections(sections, target=60, overlap=10)
    sheet_chunks = [chunk for chunk in chunks if chunk.locator.sheet_name == "S"]
    assert sheet_chunks[0].locator.row_start == 2
    assert sheet_chunks[-1].locator.row_end == 31
    assert all("\n".join(["Name:"]) in chunk.text for chunk in sheet_chunks)
    assert chunks[-1].locator.page_number == 2
    # atomic rows are never split in the middle
    for chunk in sheet_chunks:
        assert all(line.count("Name:") == 1 for line in chunk.text.split("\n"))


def test_oversized_block_is_split() -> None:
    chunks = chunk_sections([_section(["alpha " * 1500])], target=200, overlap=20)
    assert len(chunks) >= 7
    assert estimate_tokens(chunks[0].text) <= 200


def test_citation_validation_rejects_unknown_ids() -> None:
    check = validate_citations("The score is 7.0 [S1, S9]. Also [S2] and [S7].", {"S1", "S2"})
    assert check.answer == "The score is 7.0 [S1]. Also [S2] and ."
    assert check.cited_ids == {"S1", "S2"}
    assert check.unknown_ids == {"S9", "S7"}
    assert check.warnings
    none = validate_citations("No markers here", {"S1"})
    assert none.cited_ids == set() and none.warnings
