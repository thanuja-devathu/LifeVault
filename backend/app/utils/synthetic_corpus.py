"""Deterministic synthetic text corpus for benchmarks and stress tests (not real documents)."""

from __future__ import annotations

import random
from pathlib import Path

TOPIC_VOCABULARY: dict[str, list[str]] = {
    "admissions": [
        "university",
        "admission",
        "requirement",
        "deadline",
        "application",
        "graduate",
        "IELTS",
        "TOEFL",
        "score",
        "essay",
        "recommendation",
        "tuition",
        "scholarship",
    ],
    "travel": [
        "flight",
        "hotel",
        "booking",
        "itinerary",
        "passport",
        "visa",
        "airport",
        "luggage",
        "reservation",
        "confirmation",
        "train",
        "ticket",
    ],
    "finance": [
        "invoice",
        "payment",
        "balance",
        "statement",
        "budget",
        "rent",
        "salary",
        "tax",
        "receipt",
        "expense",
        "savings",
        "account",
        "transfer",
    ],
    "health": [
        "appointment",
        "prescription",
        "clinic",
        "doctor",
        "insurance",
        "vaccine",
        "report",
        "diagnosis",
        "pharmacy",
        "checkup",
    ],
    "work": [
        "project",
        "meeting",
        "deadline",
        "report",
        "client",
        "proposal",
        "review",
        "roadmap",
        "sprint",
        "release",
        "feedback",
        "contract",
    ],
}
FILLER_WORDS = [
    "the",
    "of",
    "and",
    "to",
    "in",
    "for",
    "with",
    "on",
    "at",
    "from",
    "by",
    "about",
    "as",
    "into",
    "like",
    "through",
    "after",
    "over",
    "between",
    "out",
    "against",
    "during",
    "without",
    "before",
    "under",
    "around",
    "among",
]
WORDS_PER_PARAGRAPH = 60
TOPIC_WORD_PROBABILITY = 0.35


def make_corpus(
    directory: Path, documents: int, words_per_document: int, seed: int = 7
) -> list[tuple[Path, str]]:
    """Write ``documents`` text files and return ``(path, topic)`` pairs. Same seed, same corpus."""
    random_generator = random.Random(seed)
    directory.mkdir(parents=True, exist_ok=True)
    topics = list(TOPIC_VOCABULARY)
    corpus: list[tuple[Path, str]] = []
    for i in range(documents):
        topic = topics[i % len(topics)]
        vocabulary = TOPIC_VOCABULARY[topic]
        paragraphs = []
        for _ in range(max(1, words_per_document // WORDS_PER_PARAGRAPH)):
            words = [
                random_generator.choice(
                    vocabulary
                    if random_generator.random() < TOPIC_WORD_PROBABILITY
                    else FILLER_WORDS
                )
                for _ in range(WORDS_PER_PARAGRAPH)
            ]
            paragraphs.append(" ".join(words) + ".")
        path = directory / f"{topic}_{i:04d}.txt"
        path.write_text("\n\n".join(paragraphs), encoding="utf-8")
        corpus.append((path, topic))
    return corpus


def make_queries(count: int, seed: int = 11, terms_per_query: int = 3) -> list[str]:
    """Random in-topic keyword queries over the same vocabulary."""
    random_generator = random.Random(seed)
    topics = list(TOPIC_VOCABULARY)
    return [
        " ".join(
            random_generator.sample(
                TOPIC_VOCABULARY[random_generator.choice(topics)], terms_per_query
            )
        )
        for _ in range(count)
    ]
