"""Document-level ranking: groups ranked chunks by file and orders the files.

Rules (documented in docs/architecture.md):
* A document's score is its best chunk weight plus a tiny bounded contribution (at most 1%) from
  its next strong chunks. Weights are nearly flat, so a larger share would let a file with several
  weak chunks outrank the file holding the single best match.
* Chunk weight is ``1 / (RANK_CONSTANT + chunk_rank)``: rank-based, so scores are comparable
  across keyword, semantic, hybrid and reranked lists.
* Generated metadata (keywords, category) is only a *soft* signal: it can lift a document by at most
  ``METADATA_BOOST_MAX`` of its best-chunk weight and never removes a document from the results.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.retrieval.results import ResolvedChunk
from app.retrieval.snippets import light_stem

RANK_CONSTANT = 60
EXTRA_CHUNKS = 2
EXTRA_WEIGHT = 0.005  # extras add at most 1%: less than the gap between neighbouring ranks
METADATA_BOOST_MAX = 0.05
METADATA_MATCHES_FOR_MAX_BOOST = 3


@dataclass(frozen=True)
class DocumentGroup:
    """Chunks of one document, best first, with the document's ranking score."""

    chunks: list[ResolvedChunk]
    score: float

    @property
    def best(self) -> ResolvedChunk:
        return self.chunks[0]


def chunk_weight(rank: int) -> float:
    return 1.0 / (RANK_CONSTANT + rank)


def metadata_matches(chunk: ResolvedChunk, query_terms: list[str]) -> int:
    """How many query terms appear among the document's generated keywords or category."""
    vocabulary = {light_stem(keyword.lower()) for keyword in chunk.keywords}
    if chunk.category:
        vocabulary.update(
            light_stem(word.lower()) for word in chunk.category.replace("/", " ").split()
        )
    return sum(1 for term in set(query_terms) if light_stem(term.lower()) in vocabulary)


def score_document(chunks: list[ResolvedChunk], query_terms: list[str]) -> float:
    weights = [chunk_weight(chunk.rank) for chunk in chunks]
    score = weights[0] + EXTRA_WEIGHT * sum(weights[1 : 1 + EXTRA_CHUNKS])
    matches = min(metadata_matches(chunks[0], query_terms), METADATA_MATCHES_FOR_MAX_BOOST)
    boost = METADATA_BOOST_MAX * weights[0] * matches / METADATA_MATCHES_FOR_MAX_BOOST
    return score + boost


def rank_documents(chunks: list[ResolvedChunk], query_terms: list[str]) -> list[DocumentGroup]:
    """Group chunks (already ranked best-first) by document and order documents by score."""
    by_document: dict[str, list[ResolvedChunk]] = {}
    for chunk in chunks:
        by_document.setdefault(chunk.document_id, []).append(chunk)
    groups = [
        DocumentGroup(items, score_document(items, query_terms)) for items in by_document.values()
    ]
    # Deterministic: score, then best chunk rank, then document id.
    return sorted(groups, key=lambda group: (-group.score, group.best.rank, group.best.document_id))
