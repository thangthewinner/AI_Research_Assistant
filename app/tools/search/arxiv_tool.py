from __future__ import annotations
import arxiv

PAPER_FIELDS = ["title", "authors", "summary", "pdf_url", "published", "entry_id"]


def search_arxiv(query: str, max_results: int = 20) -> list[dict]:
    """
    Search arXiv for papers matching the query.

    Returns list of dicts:
    {
        "arxiv_id": str,
        "title": str,
        "authors": list[str],
        "abstract": str,
        "url": str,
        "pdf_url": str,
        "year": int,
        "published": str,
    }
    On failure, returns [].
    """
    try:
        client = arxiv.Client()
        search = arxiv.Search(
            query=query,
            max_results=max_results,
            sort_by=arxiv.SortCriterion.Relevance,
        )
        results = []
        for result in client.results(search):
            arxiv_id = result.entry_id.split("/")[-1]
            year = result.published.year if result.published else None
            results.append(
                {
                    "arxiv_id": arxiv_id,
                    "title": result.title,
                    "authors": [str(a) for a in result.authors],
                    "abstract": result.summary,
                    "url": result.entry_id,
                    "pdf_url": result.pdf_url,
                    "year": year,
                    "published": result.published.isoformat()
                    if result.published
                    else "",
                }
            )
            if len(results) >= max_results:
                break
        return results
    except Exception:
        return []


def download_paper_text(arxiv_id: str) -> str:
    """
    Fetch plain-text abstract for a paper.
    Returns abstract text suitable for ChromaDB indexing.
    Falls back to empty string on error.
    """
    try:
        client = arxiv.Client()
        search = arxiv.Search(id_list=[arxiv_id])
        results = list(client.results(search))
        if results:
            return results[0].summary
        return ""
    except Exception:
        return ""
