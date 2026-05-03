from __future__ import annotations

import asyncio
import re
from typing import TypedDict


class SearchResult(TypedDict):
    papers: list[dict]
    sources_tried: list[str]
    errors: list[str]


def _normalize_ss(papers: list[dict]) -> list[dict]:
    for p in papers:
        p.setdefault("arxiv_id", None)
        p.setdefault("abstract", "")
        p.setdefault("paper_id", p.get("paper_id", ""))
    return papers


def _normalize_arxiv(papers: list[dict]) -> list[dict]:
    for p in papers:
        p.setdefault("openalex_id", None)
        p.setdefault("paper_id", None)
    return papers


def _deduplicate_cross_source(papers: list[dict]) -> list[dict]:
    seen_dois: set[str] = set()
    seen_arxiv: set[str] = set()
    seen_titles: set[str] = set()
    out: list[dict] = []

    for p in papers:
        doi = (p.get("doi") or "").replace("https://doi.org/", "").lower().strip()
        arxiv = (p.get("arxiv_id") or "").lower().strip()
        title_key = (p.get("title") or "").lower().strip()[:80]

        if doi and doi in seen_dois:
            continue
        if arxiv and arxiv in seen_arxiv:
            continue
        if title_key and title_key in seen_titles:
            continue

        if doi:
            seen_dois.add(doi)
        if arxiv:
            seen_arxiv.add(arxiv)
        if title_key:
            seen_titles.add(title_key)
        out.append(p)

    return out


async def search_with_fallback(query: str, limit: int = 20) -> SearchResult:
    from app.tools.search.openalex_tool import search_openalex
    from app.tools.search.semantic_scholar_tool import search_papers
    from app.tools.search import arxiv_tool

    papers: list[dict] = []
    sources_tried: list[str] = []
    errors: list[str] = []

    # 1. OpenAlex (primary — best coverage + citations)
    try:
        results = await search_openalex(query, limit=limit)
        if results:
            papers.extend(results)
            sources_tried.append("openalex")
    except Exception as e:
        errors.append(f"openalex: {e}")

    # 2. Semantic Scholar (fallback — abstracts + better author metadata)
    if len(papers) < limit:
        try:
            remaining = limit - len(papers)
            ss_results = await search_papers(query, limit=remaining)
            ss_normalized = _normalize_ss(ss_results)
            papers.extend(ss_normalized)
            sources_tried.append("semantic_scholar")
        except Exception as e:
            errors.append(f"semantic_scholar: {e}")

    # 3. arXiv (final fallback — raw abstracts, no API key needed)
    if len(papers) < limit:
        try:
            remaining = limit - len(papers)
            loop = asyncio.get_running_loop()
            arxiv_results = await loop.run_in_executor(
                None, arxiv_tool.search_arxiv, query, remaining
            )
            arxiv_normalized = _normalize_arxiv(arxiv_results)
            papers.extend(arxiv_normalized)
            sources_tried.append("arxiv")
        except Exception as e:
            errors.append(f"arxiv: {e}")

    # Deduplicate across all sources
    papers = _deduplicate_cross_source(papers)

    return SearchResult(papers=papers, sources_tried=sources_tried, errors=errors)