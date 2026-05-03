from __future__ import annotations

import json
import os
import re
from difflib import SequenceMatcher

import httpx

CROSSREF_API = "https://api.crossref.org/works"
TITLE_MATCH_THRESHOLD = 0.85


def _parse_bib_file(bib_file: str) -> list[dict]:
    entries: list[dict] = []
    with open(bib_file) as f:
        content = f.read()

    start_pattern = re.compile(r"@\w+\{")
    i = 0
    while i < len(content):
        m = start_pattern.search(content[i:])
        if not m:
            break
        start = i + m.start()
        depth = 1
        j = i + m.end()
        while j < len(content) and depth > 0:
            if content[j] == "{":
                depth += 1
            elif content[j] == "}":
                depth -= 1
            j += 1
        block = content[start:j]

        key_match = re.search(r"@\w+\{(\w+),", block)
        doi_match = re.search(r"doi\s*=\s*\{([^}]+)\}", block, re.IGNORECASE)
        title_match = re.search(r"title\s*=\s*\{(.+?)\}", block, re.DOTALL)
        entries.append({
            "key": key_match.group(1) if key_match else "unknown",
            "doi": doi_match.group(1).strip() if doi_match else None,
            "title": title_match.group(1).strip() if title_match else "",
            "raw": block,
        })
        i = j
    return entries


def _normalize_title(title: str) -> str:
    return re.sub(r"\s+", " ", title).strip().lower()


def _title_similarity(t1: str, t2: str) -> float:
    return SequenceMatcher(None, _normalize_title(t1), _normalize_title(t2)).ratio()


async def _verify_via_crossref(doi: str) -> dict | None:
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(f"{CROSSREF_API}/{doi}")
            if resp.status_code != 200:
                return None
            data = resp.json()
            msg = data.get("message", {})
            titles = msg.get("title", [])
            return {"title": titles[0] if titles else "", "doi": doi}
    except Exception:
        return None


async def validate_citations(
    bib_file: str,
    papers_dir: str | None = None,
) -> dict:
    entries = _parse_bib_file(bib_file)

    papers_titles: list[str] = []
    if papers_dir and os.path.isdir(papers_dir):
        for fname in os.listdir(papers_dir):
            if fname.endswith(".json"):
                with open(os.path.join(papers_dir, fname)) as f:
                    try:
                        data = json.load(f)
                        if isinstance(data, list):
                            for p in data:
                                if p.get("title"):
                                    papers_titles.append(p["title"])
                        elif isinstance(data, dict) and data.get("title"):
                            papers_titles.append(data["title"])
                    except json.JSONDecodeError:
                        pass

    citations: list[dict] = []
    for entry in entries:
        cit: dict = {"key": entry["key"], "status": "unverified", "doi": entry["doi"], "title_match": None}
        if entry["doi"]:
            meta = await _verify_via_crossref(entry["doi"])
            if meta:
                cit["status"] = "verified"
                if entry["title"] and meta["title"]:
                    cit["title_match"] = _title_similarity(entry["title"], meta["title"])
                    if cit["title_match"] < TITLE_MATCH_THRESHOLD:
                        cit["status"] = "title_mismatch"
                citations.append(cit)
                continue

        if entry["title"] and papers_titles:
            best = max(_title_similarity(entry["title"], pt) for pt in papers_titles)
            cit["title_match"] = best
            if best >= TITLE_MATCH_THRESHOLD:
                cit["status"] = "verified_by_title"
            citations.append(cit)
            continue

        citations.append(cit)

    verified = sum(1 for c in citations if c["status"] in ("verified", "verified_by_title"))
    return {
        "verified_count": verified,
        "unverified_count": len(citations) - verified,
        "citations": citations,
    }
