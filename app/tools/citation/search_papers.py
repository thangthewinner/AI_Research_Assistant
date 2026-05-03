from __future__ import annotations

from app.tools.search.semantic_scholar_tool import search_papers as _ss_search
from app.tools.search.arxiv_tool import search_arxiv as _arxiv_search


async def search_semantic_scholar(query: str, limit: int = 20) -> list[dict]:
    results = await _ss_search(query, limit=limit)
    out = []
    for p in results:
        out.append({
            "title": p.get("title", ""),
            "authors": p.get("authors", []),
            "year": p.get("year"),
            "doi": None,
            "arxiv_id": p.get("arxiv_id"),
            "source": "semantic_scholar",
        })
    return out


def search_arxiv(query: str, max_results: int = 20) -> list[dict]:
    results = _arxiv_search(query, max_results=max_results)
    out = []
    for p in results:
        out.append({
            "title": p.get("title", ""),
            "authors": p.get("authors", []),
            "year": p.get("year"),
            "doi": None,
            "arxiv_id": p.get("arxiv_id"),
            "source": "arxiv",
        })
    return out
