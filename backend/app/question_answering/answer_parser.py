"""Interprets the model's raw reply: insufficient-evidence signal and validated citations."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from app.question_answering.citation_validator import validate_citations
from app.question_answering.prompts import INSUFFICIENT_MARKER

INSUFFICIENT_TEXT = (
    "The indexed documents do not contain enough information to answer this question."
)
PARTIAL_WARNING = "Parts of the reply saying that some information is missing were removed."

AnswerStatus = Literal["answered", "insufficient_evidence"]
_EMPTY_BRACKETS = re.compile(r"\[\s*\]")
_CITATION = re.compile(r"\[[^\]]*\]")
_SENTENCES = re.compile(r"(?<=[.!?])\s+")
_MONTH = r"January|February|March|April|May|June|July|August|September|October|November|December"
_VALIDATED_CITATION = r"\[S\d+\]"
_REPEATED_CITED_DATE = re.compile(
    rf"\b(?P<date>(?:{_MONTH}) \d{{1,2}}, \d{{4}})"
    rf"(?P<first>(?:\s*{_VALIDATED_CITATION})+)"
    rf"\s+and(?:\s+also)?\s+(?P=date)(?P<second>(?:\s*{_VALIDATED_CITATION})+)"
    r"(?=\s*(?:[.!?]|$))",
    re.IGNORECASE,
)

# Small models often decline in their own words instead of emitting the marker. Phrases that could
# also appear in a genuine answer ("electricity is not included") need an evidence word nearby.
_EVIDENCE_WORDS = r"(?:evidence|passages?|documents?|context|sources?|files?|text|provided)"
_REFUSAL = re.compile(
    r"\bno\s+(?:mention|information|evidence|data|records?|details?)\s+(?:of|about|on|regarding|in|for|that)\b"
    r"|\bnot\s+(?:explicitly\s+)?(?:mentioned|specified|stated|found|determined)\b"
    r"|\b(?:cannot|can't|can\s+not|could\s+not|couldn't|unable\s+to)\s+(?:be\s+)?"
    r"(?:determine|determined|answer|answered|find|found|provide|provided|say|tell|identify|fulfill)\b"
    r"|\b(?:not\s+enough|insufficient|no\s+relevant|no\s+matching)\b"
    r"|\b(?:does\s+not|do\s+not|doesn't|don't|did\s+not)\s+(?:specify|mention|state|say|indicate|list)\b"
    rf"|\b{_EVIDENCE_WORDS}\b[^.]{{0,80}}?\b(?:does\s+not|do\s+not|doesn't|don't|did\s+not)\s+"
    r"(?:contain|include|provide|have)\b",
    re.IGNORECASE,
)


@dataclass
class ParsedAnswer:
    """A model reply reduced to display text, status and the evidence IDs it validly cites."""

    answer: str
    status: AnswerStatus
    cited_ids: set[str] = field(default_factory=set)
    warnings: list[str] = field(default_factory=list)


def parse_model_output(raw: str, valid_ids: set[str]) -> ParsedAnswer:
    """Turn raw model text into an answer whose citations all map to retrieved evidence.

    The marker may appear anywhere because small models sometimes wrap it in prose; whenever it is
    present the reply is "insufficient evidence", never a factual answer. Sentences that merely
    say information is missing are removed from otherwise useful answers; when nothing else is
    left, the whole reply is treated as insufficient evidence.
    """
    text = raw.strip()
    if INSUFFICIENT_MARKER in text.upper():
        explanation = _marker_explanation(text, valid_ids)
        answer = f"{INSUFFICIENT_TEXT} {explanation}" if explanation else INSUFFICIENT_TEXT
        return ParsedAnswer(answer, "insufficient_evidence")

    kept, removed_refusal = _drop_refusal_sentences(text)
    if not re.search(r"\w", _CITATION.sub("", kept)):
        return ParsedAnswer(INSUFFICIENT_TEXT, "insufficient_evidence")
    check = validate_citations(kept, valid_ids)
    warnings = list(check.warnings)
    if removed_refusal:
        warnings.append(PARTIAL_WARNING)
    answer = _REPEATED_CITED_DATE.sub(_merge_date_citations, check.answer)
    return ParsedAnswer(answer, "answered", check.cited_ids, warnings)


def _merge_date_citations(match: re.Match[str]) -> str:
    citations = _CITATION.findall(match["first"] + match["second"])
    return f"{match['date']} {''.join(dict.fromkeys(citations))}"


def _drop_refusal_sentences(text: str) -> tuple[str, bool]:
    """Remove sentences that say the information is missing; report whether any were removed."""
    kept_lines: list[str] = []
    removed = False
    for line in text.splitlines():
        sentences = [sentence for sentence in _SENTENCES.split(line.strip()) if sentence]
        kept = [sentence for sentence in sentences if not _REFUSAL.search(sentence)]
        removed = removed or len(kept) < len(sentences)
        if kept:
            kept_lines.append(" ".join(kept))
    return "\n".join(kept_lines), removed


def _marker_explanation(text: str, valid_ids: set[str]) -> str:
    """The model's short reason that follows the marker, with only valid citations kept."""
    reason = re.sub(INSUFFICIENT_MARKER, "", text, flags=re.IGNORECASE)
    reason = _EMPTY_BRACKETS.sub("", reason).strip(" :.-\n[]")
    return validate_citations(reason, valid_ids).answer
