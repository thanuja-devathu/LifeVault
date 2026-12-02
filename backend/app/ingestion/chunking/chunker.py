"""Structure-aware chunking.

Chunks never cross section boundaries (page / heading / sheet). Within a section, blocks
(paragraphs, table rows) are packed greedily up to ``target`` tokens. Table rows are atomic unless
a single row alone exceeds the target. Overlap re-uses trailing paragraph blocks.

Token counts are an approximation (word and punctuation units); they are not model-specific.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from app.ingestion.extractors.base import Block, ExtractedSection, Locator

_TOKEN = re.compile(r"\w+|[^\w\s]", re.UNICODE)
_SENTENCE = re.compile(r"(?<=[.!?。])\s+")


def estimate_tokens(text: str) -> int:
    return len(_TOKEN.findall(text))


@dataclass
class Chunk:
    """An indexable chunk: ``index`` is 0-based within the document, offsets are approximate."""

    index: int
    text: str
    token_count: int
    section_index: int
    locator: Locator
    char_start: int = 0
    char_end: int = 0


def _with_offsets(sections: list[ExtractedSection]) -> list[list[Block]]:
    """Give every block its offset in the document text (blocks are joined with one newline)."""
    cursor = 0
    positioned: list[list[Block]] = []
    for section in sections:
        blocks = []
        for block in section.blocks:
            blocks.append(replace(block, char_start=cursor))
            cursor += len(block.text) + 1
        positioned.append(blocks)
    return positioned


def _split_oversized(block: Block, target: int) -> list[Block]:
    """Split a block that exceeds ``target`` tokens on sentence (then word) boundaries.

    Offsets of the pieces are approximate when the original whitespace differs from the rejoined text.
    """
    if estimate_tokens(block.text) <= target:
        return [block]
    pieces: list[str] = []
    pending_sentences: list[str] = []
    pending_tokens = 0
    for sentence in _SENTENCE.split(block.text):
        sentence_tokens = estimate_tokens(sentence)
        if sentence_tokens > target:
            if pending_sentences:
                pieces.append(" ".join(pending_sentences))
                pending_sentences, pending_tokens = [], 0
            words = sentence.split()
            for word_start in range(0, len(words), target):
                pieces.append(" ".join(words[word_start : word_start + target]))
            continue
        if pending_tokens + sentence_tokens > target and pending_sentences:
            pieces.append(" ".join(pending_sentences))
            pending_sentences, pending_tokens = [], 0
        pending_sentences.append(sentence)
        pending_tokens += sentence_tokens
    if pending_sentences:
        pieces.append(" ".join(pending_sentences))
    located: list[Block] = []
    search_from = 0
    for piece in (candidate for candidate in pieces if candidate.strip()):
        found = block.text.find(piece, search_from)
        offset = found if found >= 0 else search_from
        located.append(
            Block(
                piece,
                block.locator,
                atomic=False,
                kind=block.kind,
                char_start=block.char_start + offset,
            )
        )
        search_from = offset + len(piece)
    return located


def chunk_sections(sections: list[ExtractedSection], target: int, overlap: int) -> list[Chunk]:
    if overlap >= target:
        raise ValueError("overlap must be smaller than target")
    chunks: list[Chunk] = []
    for section_index, section_blocks in enumerate(_with_offsets(sections)):
        blocks: list[Block] = []
        for block in section_blocks:
            blocks.extend(_split_oversized(block, target))
        _pack_section(blocks, section_index, target, overlap, chunks)
    return chunks


@dataclass(frozen=True)
class _SizedBlock:
    block: Block
    tokens: int


def _overlap_tail(buffer: list[_SizedBlock], overlap: int) -> list[_SizedBlock]:
    """Trailing paragraph blocks (up to ``overlap`` tokens) to repeat at the start of the next chunk."""
    if overlap <= 0:
        return []
    tail: list[_SizedBlock] = []
    tail_tokens = 0
    for sized in reversed(buffer):
        if sized.block.atomic or tail_tokens + sized.tokens > overlap:
            break
        tail.insert(0, sized)
        tail_tokens += sized.tokens
    # Repeating the whole buffer would stop the next chunk from advancing.
    return tail[1:] if len(tail) == len(buffer) else tail


def _pack_section(
    blocks: list[Block], section_index: int, target: int, overlap: int, chunks: list[Chunk]
) -> None:
    """Greedily pack ``blocks`` into chunks of about ``target`` tokens, appending to ``chunks``."""
    buffer: list[_SizedBlock] = []
    buffered_tokens = 0
    unemitted_blocks = 0

    def emit_chunk() -> None:
        first_block = buffer[0].block
        locator = first_block.locator
        for sized in buffer[1:]:
            locator = locator.merged(sized.block.locator)
        text = "\n".join(sized.block.text for sized in buffer)
        char_end = max(sized.block.char_start + len(sized.block.text) for sized in buffer)
        chunks.append(
            Chunk(
                len(chunks),
                text,
                buffered_tokens,
                section_index,
                locator,
                first_block.char_start,
                char_end,
            )
        )

    for block in blocks:
        block_tokens = estimate_tokens(block.text)
        if buffer and buffered_tokens + block_tokens > target:
            if unemitted_blocks:
                emit_chunk()
            buffer = _overlap_tail(buffer, overlap)
            buffered_tokens = sum(sized.tokens for sized in buffer)
            unemitted_blocks = 0
        buffer.append(_SizedBlock(block, block_tokens))
        buffered_tokens += block_tokens
        unemitted_blocks += 1
    if buffer and unemitted_blocks:
        emit_chunk()
