from __future__ import annotations

import re
from difflib import SequenceMatcher


class VerificationResult(dict):
    pass


def normalize_title(t: str) -> str:
    return re.sub(r"[^a-z0-9]", " ", t.lower())


def _title_similarity(t1: str, t2: str) -> float:
    s = SequenceMatcher(None, normalize_title(t1), normalize_title(t2))
    return round(s.ratio(), 3)


def _author_overlap(authors1: list[str], authors2: list[str]) -> float:
    if not authors1 or not authors2:
        return 0.0
    a1 = {a.lower().strip() for a in authors1}
    a2 = {a.lower().strip() for a in authors2}
    if not a1 or not a2:
        return 0.0
    overlap = len(a1 & a2)
    return round(overlap / min(len(a1), len(a2)), 3)


def _doi_match(doi1: str, doi2: str) -> bool:
    d1 = (doi1 or "").replace("https://doi.org/", "").strip().lower()
    d2 = (doi2 or "").replace("https://doi.org/", "").strip().lower()
    return bool(d1 and d2 and d1 == d2)


def verify_citation(
    claimed: dict,
    found: dict,
    text_sample: str | None = None,
) -> dict:
    title_score = _title_similarity(
        claimed.get("title", ""),
        found.get("title", ""),
    )
    author_score = _author_overlap(
        claimed.get("authors", []),
        found.get("authors", []),
    )
    doi_ok = _doi_match(
        claimed.get("doi", ""),
        found.get("doi", ""),
    )

    issues = []
    if title_score < 0.7:
        issues.append(f"title_similarity_low:{title_score}")
    if author_score < 0.3 and title_score < 0.85:
        issues.append(f"author_overlap_low:{author_score}")

    text_similarity = None
    verified = title_score >= 0.8 and (doi_ok or author_score >= 0.4)

    return {
        "title_match": title_score,
        "author_overlap": author_score,
        "doi_match": doi_ok,
        "text_similarity": text_similarity,
        "issues": issues,
        "verified": verified,
    }