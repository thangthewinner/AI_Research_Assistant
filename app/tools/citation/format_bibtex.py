from __future__ import annotations

import re


def _extract_doi_from_bibtex(entry: str) -> str | None:
    m = re.search(r"\b(10\.\d{4,}/[^\s,}]+)", entry)
    return m.group(1) if m else None


def format_and_dedup(bibtex_entries: list[str]) -> str:
    seen_dois: set[str] = set()
    seen_keys: set[str] = set()
    deduped: list[str] = []

    for entry in bibtex_entries:
        entry = entry.strip()
        if not entry:
            continue

        doi = _extract_doi_from_bibtex(entry)
        if doi and doi in seen_dois:
            continue
        if doi:
            seen_dois.add(doi)

        key_match = re.search(r"@\w+\{(\w+),", entry)
        if key_match:
            key = key_match.group(1)
            if key in seen_keys:
                continue
            seen_keys.add(key)

        deduped.append(entry)

    return "\n\n".join(deduped) + "\n" if deduped else ""
