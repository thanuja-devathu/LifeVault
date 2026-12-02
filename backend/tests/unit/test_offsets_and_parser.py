from __future__ import annotations

from app.ingestion.chunking.chunker import chunk_sections
from app.ingestion.extractors.base import Block, ExtractedSection, Locator
from app.question_answering.answer_parser import INSUFFICIENT_TEXT, parse_model_output


def _paragraph_section(paragraphs: list[str]) -> ExtractedSection:
    blocks = [
        Block(text, Locator(page_number=1, paragraph_start=i, paragraph_end=i))
        for i, text in enumerate(paragraphs, start=1)
    ]
    return ExtractedSection("Page 1", blocks)


def test_chunk_offsets_point_into_the_document_text() -> None:
    paragraphs = [f"Paragraph {i} " + "word " * 30 for i in range(8)]
    sections = [_paragraph_section(paragraphs[:4]), _paragraph_section(paragraphs[4:])]
    document_text = "\n".join(paragraphs)  # blocks are joined with a newline
    chunks = chunk_sections(sections, target=80, overlap=0)
    assert len(chunks) >= 3
    for chunk in chunks:
        assert document_text[chunk.char_start : chunk.char_end] == chunk.text
    starts = [indexed_chunk.char_start for indexed_chunk in chunks]
    assert starts == sorted(starts) and starts[0] == 0


def test_overlapping_chunks_have_overlapping_offsets() -> None:
    paragraphs = ["alpha " * 25 for _ in range(10)]
    chunks = chunk_sections([_paragraph_section(paragraphs)], target=80, overlap=40)
    assert any(
        later.char_start < earlier.char_end
        for earlier, later in zip(chunks, chunks[1:], strict=False)
    )


def test_parser_validates_citations() -> None:
    parsed = parse_model_output("Score is 7.0 [S1][S9].", {"S1", "S2"})
    assert parsed.status == "answered"
    assert parsed.answer == "Score is 7.0 [S1]."
    assert parsed.cited_ids == {"S1"}
    assert any("unknown" in warning.lower() for warning in parsed.warnings)


def test_parser_warns_when_no_citation_is_present() -> None:
    parsed = parse_model_output("Looks like seven.", {"S1"})
    assert parsed.status == "answered" and not parsed.cited_ids and parsed.warnings


def test_parser_merges_citations_for_an_immediately_repeated_date() -> None:
    raw = (
        "The admission deadline for Fall 2027 is January 15, 2027 [S5]. "
        "The scholarship application deadline is December 20, 2026 [S1][S2][S3] "
        "and also December 20, 2026 [S3][S4]."
    )
    parsed = parse_model_output(raw, {"S1", "S2", "S3", "S4", "S5"})
    assert parsed.answer == (
        "The admission deadline for Fall 2027 is January 15, 2027 [S5]. "
        "The scholarship application deadline is December 20, 2026 [S1][S2][S3][S4]."
    )
    assert parsed.cited_ids == {"S1", "S2", "S3", "S4", "S5"}


def test_parser_preserves_dates_that_express_different_facts() -> None:
    for raw in (
        "The deadline is December 20, 2026 [S1] and also December 21, 2026 [S2].",
        "The deadline is December 20, 2026 [S1]. Results are due December 20, 2026 [S2].",
        "Submit the form by December 20, 2026 [S1] and also December 20, 2026 [S2] for the fee.",
    ):
        assert parse_model_output(raw, {"S1", "S2"}).answer == raw


def test_parser_detects_insufficient_evidence_anywhere_in_the_reply() -> None:
    for raw in (
        "INSUFFICIENT_EVIDENCE The files do not mention it.",
        "I cannot answer [INSUFFICIENT_EVIDENCE].",
    ):
        parsed = parse_model_output(raw, {"S1"})
        assert parsed.status == "insufficient_evidence"
        assert parsed.answer.startswith(INSUFFICIENT_TEXT)
        assert not parsed.cited_ids
    assert "[INSUFFICIENT" not in parse_model_output("x [INSUFFICIENT_EVIDENCE]", {"S1"}).answer


def test_parser_treats_plain_language_refusals_as_insufficient_evidence() -> None:
    refusals = (
        "I am unable to provide information about the president as the provided evidence does "
        "not contain any relevant data [S8].",
        "The documents do not mention this topic [S1].",
        "There is not enough information to answer [S2].",
        "The lease agreement does not specify the number of bedrooms [S2].",
        "There is no information about your mother in the provided evidence passages [S1-S8].",
    )
    for raw in refusals:
        parsed = parse_model_output(raw, {"S1", "S2", "S8"})
        assert parsed.status == "insufficient_evidence"
        assert not parsed.cited_ids
    answered = parse_model_output("The deadline is December 1 [S1].", {"S1"})
    assert answered.status == "answered"


def test_parser_keeps_the_answer_and_drops_a_trailing_missing_info_remark() -> None:
    raw = "Jörg Müller is an engineer [S1]. The type of his job is not specified in the evidence [S2-S3]."
    parsed = parse_model_output(raw, {"S1", "S2", "S3"})
    assert parsed.status == "answered"
    assert parsed.answer == "Jörg Müller is an engineer [S1]."
    assert parsed.cited_ids == {"S1"}


def test_parser_does_not_mistake_genuine_negative_answers_for_refusals() -> None:
    for raw in (
        "Electricity is not included in the rent [S1].",
        "The lease does not include a pool [S1].",
    ):
        parsed = parse_model_output(raw, {"S1"})
        assert parsed.status == "answered" and parsed.cited_ids == {"S1"}


def test_citation_ranges_are_expanded_to_valid_ids() -> None:
    from app.question_answering.citation_validator import validate_citations

    check = validate_citations("Rent is $1,850 [S1-S3].", {"S1", "S2"})
    assert check.answer == "Rent is $1,850 [S1][S2]."
    assert check.cited_ids == {"S1", "S2"} and check.unknown_ids == {"S3"}
