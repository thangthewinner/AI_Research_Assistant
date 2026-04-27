from __future__ import annotations

import httpx

CROSSREF_API = "https://api.crossref.org/works"


async def doi_to_bibtex(doi: str) -> str | None:
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{CROSSREF_API}/{doi}/transform/application/x-bibtex",
            )
            if resp.status_code != 200:
                return None
            return resp.text.strip()
    except Exception:
        return None
