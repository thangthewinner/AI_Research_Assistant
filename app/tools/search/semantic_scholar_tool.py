from __future__ import annotations
import httpx

SS_API = "https://api.semanticscholar.org/graph/v1"
SS_FIELDS = "title,abstract,year,authors,externalIds,url"


async def search_papers(query: str, limit: int = 20) -> list[dict]:
    """
    Search Semantic Scholar for papers.
    On API failure, returns [].
    """
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(
                f"{SS_API}/paper/search",
                params={"query": query, "limit": limit, "fields": SS_FIELDS},
            )
            if response.status_code == 404:
                return []
            if response.status_code == 429:
                import asyncio

                await asyncio.sleep(2)
                response = await client.get(
                    f"{SS_API}/paper/search",
                    params={"query": query, "limit": limit, "fields": SS_FIELDS},
                )
            if response.status_code != 200:
                return []
            data = response.json()
            papers = []
            for paper in data.get("data", []):
                authors = [a["name"] for a in paper.get("authors", [])]
                papers.append(
                    {
                        "paper_id": paper.get("paperId", ""),
                        "title": paper.get("title", ""),
                        "authors": authors,
                        "abstract": paper.get("abstract", "") or "",
                        "year": paper.get("year"),
                        "url": paper.get("url", ""),
                        "arxiv_id": paper.get("externalIds", {}).get("ArXiv"),
                    }
                )
            return papers
    except Exception:
        return []


async def get_paper_details(paper_id: str) -> dict | None:
    """
    Fetch full details for a single paper by Semantic Scholar ID.
    Returns None on failure.
    """
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(
                f"{SS_API}/paper/{paper_id}",
                params={"fields": SS_FIELDS},
            )
            if response.status_code != 200:
                return None
            paper = response.json()
            return {
                "paper_id": paper.get("paperId", ""),
                "title": paper.get("title", ""),
                "authors": [a["name"] for a in paper.get("authors", [])],
                "abstract": paper.get("abstract", "") or "",
                "year": paper.get("year"),
                "url": paper.get("url", ""),
                "arxiv_id": paper.get("externalIds", {}).get("ArXiv"),
            }
    except Exception:
        return None
