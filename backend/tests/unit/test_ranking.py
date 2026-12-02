from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.file_search.ranking import (
    METADATA_BOOST_MAX,
    chunk_weight,
    metadata_matches,
    rank_documents,
    score_document,
)
from app.retrieval.results import ResolvedChunk


def make_chunk(
    chunk_id: str,
    document_id: str,
    rank: int,
    *,
    keywords: tuple[str, ...] = (),
    category: str | None = None,
) -> ResolvedChunk:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    return ResolvedChunk(
        chunk_id=chunk_id,
        rank=rank,
        score=1.0,
        score_label="RRF ranking score",
        document_id=document_id,
        filename=f"{document_id}.txt",
        extension="txt",
        mime_type="text/plain",
        file_size_bytes=1,
        created_at=now,
        modified_at=now,
        text="text",
        locator={},
        category=category,
        keywords=keywords,
    )


def test_one_document_with_many_chunks_does_not_dominate() -> None:
    chunks = [make_chunk(f"a{i}", "A", rank=i) for i in range(1, 7)]
    chunks.insert(1, make_chunk("b1", "B", rank=2))  # B's only chunk is ranked 2nd overall
    chunks = [replace_rank(chunk, i) for i, chunk in enumerate(chunks, start=1)]
    groups = rank_documents(chunks, [])
    # A has the best chunk, but B (a single strong chunk) must still outrank A's weak extras.
    assert [group.best.document_id for group in groups] == ["A", "B"]
    bounded = score_document(groups[0].chunks, [])
    assert bounded < chunk_weight(1) * 1.6  # extras contribute a bounded amount


def test_best_chunk_beats_many_weaker_chunks_of_another_document() -> None:
    chunks = [make_chunk("b1", "B", rank=1)]
    chunks += [make_chunk(f"a{i}", "A", rank=i) for i in range(2, 12)]
    groups = rank_documents(chunks, [])
    assert [group.best.document_id for group in groups] == ["B", "A"]


def replace_rank(chunk: ResolvedChunk, rank: int) -> ResolvedChunk:
    chunk.rank = rank
    return chunk


def test_metadata_is_a_bounded_soft_signal_and_never_filters() -> None:
    plain = make_chunk("p", "plain", rank=1)
    tagged = make_chunk(
        "t", "tagged", rank=2, keywords=("ielts", "admission"), category="Education"
    )
    terms = ["ielts", "admission", "education"]
    assert metadata_matches(tagged, terms) == 3
    assert metadata_matches(plain, terms) == 0

    boosted = score_document([tagged], terms)
    unboosted = score_document([tagged], [])
    assert boosted > unboosted
    assert boosted - unboosted <= METADATA_BOOST_MAX * chunk_weight(2) + 1e-12

    # Rank weights are flat, so the 5% cap lifts a metadata match by only ~3 ranks:
    near = rank_documents([plain, tagged], terms)  # tagged is 1 rank behind -> can overtake
    assert [group.best.document_id for group in near] == ["tagged", "plain"]
    far_tagged = make_chunk(
        "t5", "far", rank=5, keywords=("ielts", "admission"), category="Education"
    )
    far = rank_documents([plain, far_tagged], terms)  # 4 ranks behind -> cannot overtake
    assert [group.best.document_id for group in far] == ["plain", "far"]  # and is never dropped


def test_ranking_is_deterministic_on_ties() -> None:
    first_chunk = make_chunk("a", "doc-a", rank=1)
    second_chunk = make_chunk("b", "doc-b", rank=1)
    first = [group.best.document_id for group in rank_documents([first_chunk, second_chunk], [])]
    second = [group.best.document_id for group in rank_documents([second_chunk, first_chunk], [])]
    assert first == second == ["doc-a", "doc-b"]


def test_metadata_matching_handles_plurals() -> None:
    chunk = make_chunk("x", "d", rank=1, keywords=("requirements",))
    assert metadata_matches(chunk, ["requirement"]) == 1


@pytest.mark.parametrize("rank", [1, 5, 50])
def test_chunk_weight_decreases(rank: int) -> None:
    assert chunk_weight(rank) > chunk_weight(rank + 1)
