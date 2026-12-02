"""Maps citation markers in model output to retrieved evidence IDs; rejects unknown IDs."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_GROUP = re.compile(r"\[\s*((?:S\d+(?:\s*[-–]\s*S?\d+)?\s*[,;]?\s*)+)\]", re.IGNORECASE)
_ID_OR_RANGE = re.compile(r"S(\d+)(?:\s*[-–]\s*S?(\d+))?", re.IGNORECASE)
MAX_RANGE = 30


@dataclass
class CitationCheck:
    """Answer text with unknown citations stripped, and which IDs were kept or removed."""

    answer: str
    cited_ids: set[str] = field(default_factory=set)
    unknown_ids: set[str] = field(default_factory=set)
    warnings: list[str] = field(default_factory=list)


def _expand_ids(group: str) -> list[str]:
    """``S1, S3-S5`` -> ``S1, S3, S4, S5`` (models often cite ranges)."""
    ids: list[str] = []
    for start, end in _ID_OR_RANGE.findall(group):
        first, last = int(start), int(end or start)
        if last < first or last - first >= MAX_RANGE:
            last = first
        ids.extend(f"S{passage_number}" for passage_number in range(first, last + 1))
    return ids


def validate_citations(answer: str, valid_ids: set[str]) -> CitationCheck:
    """Keep only ``[S<n>]`` markers present in ``valid_ids`` and warn about removed or missing ones."""
    check = CitationCheck(answer=answer)

    def replace(match: re.Match[str]) -> str:
        ids = _expand_ids(match.group(1))
        known = [i for i in dict.fromkeys(ids) if i in valid_ids]
        check.unknown_ids.update(i for i in ids if i not in valid_ids)
        check.cited_ids.update(known)
        return "".join(f"[{i}]" for i in known)

    check.answer = _GROUP.sub(replace, answer).strip()
    if check.unknown_ids:
        check.warnings.append(
            "Removed citations to unknown sources: " + ", ".join(sorted(check.unknown_ids))
        )
    if not check.cited_ids:
        check.warnings.append(
            "The answer contains no valid source citations; verify it against the sources."
        )
    return check
