"""Query analysis: normalisation, quoted-phrase extraction and safe FTS5 query construction."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

MAX_QUERY_LENGTH = 500

STOPWORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "been",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "for",
        "from",
        "had",
        "has",
        "have",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "me",
        "my",
        "of",
        "on",
        "or",
        "our",
        "please",
        "should",
        "so",
        "than",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "to",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "whom",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
        "find",
        "show",
        "tell",
        "give",
        "get",
        "about",
        "any",
        "all",
        "some",
        "also",
        "just",
        "not",
        "no",
        "than",
        "too",
        "very",
    ]
)

_TOKEN = re.compile(r"\w+", re.UNICODE)
_PHRASE = re.compile(r'"([^"]{2,200})"')


@dataclass(frozen=True)
class ParsedQuery:
    """A query analysed once for reuse; ``fts_query`` is injection-safe and empty if unsearchable.

    ``terms`` and ``phrases`` are lower-cased, with stopwords removed from ``terms``.
    """

    raw: str
    normalized: str
    terms: list[str] = field(default_factory=list)
    phrases: list[str] = field(default_factory=list)
    fts_query: str = ""

    @property
    def is_empty(self) -> bool:
        return not self.fts_query


def normalize_query(raw: str) -> str:
    text = unicodedata.normalize("NFKC", raw)
    return re.sub(r"\s+", " ", text).strip()


def parse_query(raw: str) -> ParsedQuery:
    """Build an FTS5 query from user text without ever passing user syntax through.

    Every term/phrase is emitted as a quoted FTS5 string (alphanumerics only), joined with OR so
    natural-language questions still match; BM25 ranks documents containing more/rarer terms
    higher. Numbers and identifiers are preserved; only common English stopwords are dropped.
    """
    normalized = normalize_query(raw)
    phrases = [
        " ".join(_TOKEN.findall(phrase_match.lower()))
        for phrase_match in _PHRASE.findall(normalized)
    ]
    phrases = [phrase for phrase in phrases if phrase]
    without_quotes = _PHRASE.sub(" ", normalized)
    tokens = [token.lower() for token in _TOKEN.findall(without_quotes)]
    terms = [token for token in tokens if token not in STOPWORDS]
    if not terms and not phrases:
        terms = tokens
    unique_terms = list(dict.fromkeys(terms))
    parts = [f'"{phrase}"' for phrase in phrases] + [f'"{token}"' for token in unique_terms]
    phrase_terms = [word for phrase in phrases for word in phrase.split()]
    return ParsedQuery(
        raw=raw,
        normalized=normalized,
        terms=unique_terms + [word for word in phrase_terms if word not in unique_terms],
        phrases=phrases,
        fts_query=" OR ".join(parts),
    )
