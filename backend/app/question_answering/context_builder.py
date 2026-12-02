"""Evidence selection under a token budget, with source IDs (S1, S2, ...)."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from app.ingestion.chunking.chunker import estimate_tokens
from app.retrieval.service import ResolvedChunk

MAX_CHUNKS_PER_DOCUMENT = 3
PER_PASSAGE_OVERHEAD_TOKENS = 30


@dataclass(frozen=True)
class EvidenceItem:
    """A chunk selected as model context, labelled with the citation ID (``S1``, ``S2``...)."""

    citation_id: str
    chunk: ResolvedChunk


def select_evidence(
    chunks: list[ResolvedChunk], max_chunks: int, max_tokens: int
) -> list[EvidenceItem]:
    """Pick diverse, high-ranked chunks: no duplicates, capped per document, within budget."""
    selected: list[EvidenceItem] = []
    per_document: dict[str, int] = {}
    seen: set[str] = set()
    used = 0
    for chunk in chunks:
        if len(selected) >= max_chunks:
            break
        fingerprint = hashlib.sha1(
            re.sub(r"\W+", " ", chunk.text.lower())[:300].encode()
        ).hexdigest()
        if fingerprint in seen or per_document.get(chunk.document_id, 0) >= MAX_CHUNKS_PER_DOCUMENT:
            continue
        cost = estimate_tokens(chunk.text) + PER_PASSAGE_OVERHEAD_TOKENS
        if used + cost > max_tokens:
            if not selected:  # always keep at least the best chunk
                selected.append(EvidenceItem("S1", chunk))
                break
            continue
        seen.add(fingerprint)
        per_document[chunk.document_id] = per_document.get(chunk.document_id, 0) + 1
        used += cost
        selected.append(EvidenceItem(f"S{len(selected) + 1}", chunk))
    return selected


def format_evidence(items: list[EvidenceItem]) -> str:
    blocks = []
    for evidence_item in items:
        label = evidence_item.chunk.locator.get("label", "Document")
        blocks.append(
            f"[{evidence_item.citation_id}] file: {evidence_item.chunk.filename} | location: {label}\n{evidence_item.chunk.text}"
        )
    return "\n\n".join(blocks)
