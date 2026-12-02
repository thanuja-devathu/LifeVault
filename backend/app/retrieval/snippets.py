"""Snippet generation and term highlighting."""

from __future__ import annotations

import re

from app.retrieval.query_parser import ParsedQuery

SNIPPET_CHARS = 320
_SUFFIXES = ("ations", "ation", "ings", "ing", "ies", "es", "ed", "s")


def light_stem(term: str) -> str:
    for suffix in _SUFFIXES:
        if len(term) - len(suffix) >= 4 and term.endswith(suffix):
            return term[: -len(suffix)]
    return term


def _term_patterns(query: ParsedQuery) -> list[re.Pattern[str]]:
    return [
        re.compile(rf"\b{re.escape(light_stem(term))}\w*", re.IGNORECASE | re.UNICODE)
        for term in query.terms
    ]


def make_snippet(
    text: str, query: ParsedQuery, width: int = SNIPPET_CHARS
) -> tuple[str, list[str]]:
    """Return (snippet, matched words as they appear in the snippet)."""
    flat = re.sub(r"\s+", " ", text).strip()
    patterns = _term_patterns(query)
    first = None
    for pattern in patterns:
        match = pattern.search(flat)
        if match and (first is None or match.start() < first):
            first = match.start()
    if len(flat) <= width:
        start, end = 0, len(flat)
    else:
        start = max(0, (first or 0) - width // 4)
        if start > 0:
            space = flat.find(" ", start)
            start = space + 1 if 0 <= space < start + 30 else start
        end = min(len(flat), start + width)
        if end < len(flat):
            space = flat.rfind(" ", start, end)
            end = space if space > start + width // 2 else end
    snippet = flat[start:end].strip()
    if start > 0:
        snippet = "…" + snippet
    if end < len(flat):
        snippet += "…"
    return snippet, matched_words(snippet, patterns)


def matched_words(snippet: str, patterns: list[re.Pattern[str]]) -> list[str]:
    seen: dict[str, None] = {}
    for pattern in patterns:
        for match in pattern.finditer(snippet):
            seen.setdefault(match.group(0), None)
    return list(seen)
