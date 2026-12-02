"""Rule-based document metadata: category, keywords and a leading-text summary (not LLM output)."""

from __future__ import annotations

import re
from collections import Counter

from app.retrieval.query_parser import STOPWORDS

_WORD = re.compile(r"[^\W\d_]{4,}", re.UNICODE)

CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("Invoice / Receipt", ("invoice", "receipt", "amount due", "total due", "billing")),
    ("Resume / CV", ("curriculum vitae", "resume", "work experience", "skills")),
    (
        "Admissions / Education",
        ("admission", "university", "graduate", "transcript", "ielts", "toefl", "gpa"),
    ),
    ("Legal / Contract", ("agreement", "contract", "hereby", "liability", "clause")),
    ("Financial", ("statement", "balance", "transaction", "tax", "salary", "payment")),
    ("Medical", ("patient", "diagnosis", "prescription", "clinic", "medical")),
    ("Travel", ("itinerary", "flight", "booking", "hotel", "passport", "visa")),
    ("Notes / Draft", ("notes", "draft", "todo", "meeting")),
]


def infer_category(filename: str, text: str) -> str | None:
    haystack = f"{filename} {text[:4000]}".lower()
    best: tuple[int, str] | None = None
    for name, needles in CATEGORY_RULES:
        score = sum(haystack.count(needle) for needle in needles)
        if score and (best is None or score > best[0]):
            best = (score, name)
    return best[1] if best else None


def extract_keywords(text: str, limit: int = 8) -> list[str]:
    counts = Counter(word.lower() for word in _WORD.findall(text[:50_000]))
    ranked = [
        (word, count) for word, count in counts.items() if word not in STOPWORDS and count >= 2
    ]
    ranked.sort(key=lambda word_count: (-word_count[1], word_count[0]))
    return [word for word, _ in ranked[:limit]]


def leading_summary(text: str, limit: int = 280) -> str | None:
    flat = re.sub(r"\s+", " ", text).strip()
    if not flat:
        return None
    if len(flat) <= limit:
        return flat
    truncated = flat[:limit].rsplit(" ", 1)[0]
    return truncated + "…"
