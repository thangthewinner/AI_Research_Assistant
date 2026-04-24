from __future__ import annotations

import httpx

OPENALEX_API = "https://api.openalex.org"


async def search_openalex(query: str, limit: int = 20) -> list[dict]:
    try:
        async def _search(client: httpx.AsyncClient) -> list[dict]:
            resp = await client.get(
                f"{OPENALEX_API}/works",
                params={
                    "filter": f"title.search:{query}",
                    "per-page": min(limit, 50),
                },
                headers={"Accept": "application/json"},
            )
            if resp.status_code == 429:
                import asyncio
                await asyncio.sleep(2)
                resp = await client.get(
                    f"{OPENALEX_API}/works",
                    params={
                        "filter": f"title.search:{query}",
                        "per-page": min(limit, 50),
                    },
                    headers={"Accept": "application/json"},
                )
            if resp.status_code != 200:
                return []
            return resp.json().get("results", [])

        async with httpx.AsyncClient(timeout=15.0) as client:
            raw_results = await _search(client)

        papers = []
        seen_dois = set()

        for raw in raw_results:
            if len(papers) >= limit:
                break

            doi = (raw.get("doi") or "").replace("https://doi.org/", "")
            if doi and doi in seen_dois:
                continue
            if doi:
                seen_dois.add(doi)

            author_names = []
            for a in (raw.get("authorships") or [])[:10]:
                name = (a.get("author") or {}).get("display_name", "")
                if name:
                    author_names.append(name)

            arxiv_id = _extract_arxiv_id(raw)
            abstract = _reconstruct_abstract(raw.get("abstract_inverted_index"))

            locations = raw.get("locations") or []
            landing_url = doi.replace("https://doi.org/", "")
            pdf_url = ""
            for loc in locations:
                if not isinstance(loc, dict):
                    continue
                src = loc.get("source") or {}
                if src.get("type") == "repository":
                    landing_url = loc.get("landing_page_url") or landing_url
                oa_loc = loc.get("best_oa_location") or loc
                if isinstance(oa_loc, dict) and oa_loc.get("pdf_url"):
                    pdf_url = oa_loc.get("pdf_url", "")
                    landing_url = landing_url or oa_loc.get("landing_page_url") or ""

            papers.append({
                "openalex_id": raw.get("id", ""),
                "title": (raw.get("title") or "").strip(),
                "authors": author_names,
                "abstract": abstract,
                "year": raw.get("publication_year"),
                "url": landing_url,
                "pdf_url": pdf_url,
                "doi": doi,
                "arxiv_id": arxiv_id,
                "source": "openalex",
                "cited_by_count": raw.get("cited_by_count") or 0,
            })

        return papers
    except Exception:
        return []


def _extract_arxiv_id(raw: dict) -> str | None:
    for loc in (raw.get("locations") or []):
        if not isinstance(loc, dict):
            continue
        lp = (loc.get("landing_page_url") or "").lower()
        if "arxiv.org/abs" in lp:
            return lp.split("arxiv.org/abs/")[-1].strip()
    return None


def _reconstruct_abstract(inverted_index: dict | None) -> str:
    if not inverted_index:
        return ""
    try:
        words = []
        for word, positions in sorted(inverted_index.items(), key=lambda x: min(x[1])):
            words.extend([word] * len(positions))
        return " ".join(words)
    except Exception:
        return ""