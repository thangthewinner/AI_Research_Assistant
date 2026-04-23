from __future__ import annotations
import asyncio
import httpx
import numpy as np
from app.memory.paper_memory import PaperMemory

SS_API = "https://api.semanticscholar.org/graph/v1"


class NoveltyChecker:
    """Check novelty of research ideas against published work."""

    def __init__(self, paper_memory: PaperMemory, embedder):
        """
        Args:
            paper_memory: Project's PaperMemory for local fallback
            embedder: Callable[[list[str]], list[list[float]] — same embed fn as VectorMemory
        """
        self.paper_memory = paper_memory
        self.embedder = embedder

    async def check_novelty(
        self,
        idea_title: str,
        idea_abstract: str,
    ) -> dict:
        """
        Compute novelty score for a research idea.

        Returns:
        {
            "novelty_score": float,        # 0.0 (identical) — 1.0 (novel)
            "assessment": str,             # "highly novel" / "moderately novel" / "likely incremental"
            "similar_papers": list[dict],  # top-5 most similar
        }
        """
        query = f"{idea_title} {idea_abstract}"
        idea_embedding = self.embedder([query])[0]

        # Search both APIs concurrently
        ss_papers, arxiv_papers = await asyncio.gather(
            self._search_semantic_scholar(query),
            self._search_arxiv(query),
            return_exceptions=True,
        )

        # Fallback to PaperMemory if both failed
        if isinstance(ss_papers, Exception) and isinstance(arxiv_papers, Exception):
            ss_papers = []
            arxiv_papers = []
            try:
                local_results = self.paper_memory.query_paper(query, n_results=10)
                ss_papers = [
                    {"title": r["doc"], "embedding": self.embedder([r["doc"]])[0]}
                    for r in local_results
                ]
            except Exception:
                ss_papers = []

        all_papers = []
        if isinstance(ss_papers, list):
            all_papers.extend(ss_papers)
        if isinstance(arxiv_papers, list):
            all_papers.extend(arxiv_papers)

        if not all_papers:
            return {
                "novelty_score": 1.0,
                "assessment": "no comparison data",
                "similar_papers": [],
            }

        # Compute cosine similarities (skip papers with mismatched embedding dimensions)
        idea_dim = len(idea_embedding)
        max_sim = 0.0
        for paper in all_papers[:10]:
            paper_emb = paper.get("embedding", [])
            if not paper_emb:
                continue
            if len(paper_emb) != idea_dim:
                continue
            sim = float(
                np.dot(idea_embedding, paper_emb)
                / (np.linalg.norm(idea_embedding) * np.linalg.norm(paper_emb) + 1e-8)
            )
            if sim > max_sim:
                max_sim = sim

        novelty_score = round(1.0 - max_sim, 3)

        if novelty_score >= 0.7:
            assessment = "highly novel"
        elif novelty_score >= 0.4:
            assessment = "moderately novel"
        else:
            assessment = "likely incremental — review similar papers below"

        return {
            "novelty_score": novelty_score,
            "assessment": assessment,
            "similar_papers": all_papers[:5],
        }

    async def _search_semantic_scholar(self, query: str) -> list[dict]:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.get(
                    f"{SS_API}/paper/search",
                    params={"query": query, "limit": 10, "fields": "title,abstract"},
                )
                if response.status_code != 200:
                    return []
                data = response.json()
                papers = []
                for paper in data.get("data", []):
                    text = f"{paper.get('title', '')} {paper.get('abstract', '')}"
                    emb = self.embedder([text])[0]
                    papers.append({"title": paper.get("title", ""), "embedding": emb})
                return papers
        except Exception:
            return []

    async def _search_arxiv(self, query: str) -> list[dict]:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.get(
                    "https://export.arxiv.org/api/query",
                    params={"search_query": query, "max_results": 10},
                )
                if response.status_code != 200:
                    return []
                import xml.etree.ElementTree as ET

                root = ET.fromstring(response.text)
                papers = []
                for entry in root.findall(".//{http://www.w3.org/2005/Atom}entry"):
                    title = entry.findtext("{http://www.w3.org/2005/Atom}title", "")
                    summary = entry.findtext("{http://www.w3.org/2005/Atom}summary", "")
                    text = f"{title} {summary}"
                    emb = self.embedder([text])[0]
                    papers.append({"title": title, "embedding": emb})
                return papers
        except Exception:
            return []
