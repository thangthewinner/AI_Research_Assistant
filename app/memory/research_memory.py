from __future__ import annotations
import time
from app.memory.vector_memory import VectorMemory

CATEGORIES = ("ideation", "experiment", "writing")
TIME_DECAY_FACTOR = 0.95  # per day


class ResearchMemory(VectorMemory):
    COLLECTION = "research"

    def add(
        self,
        content: str,
        doc_id: str,
        category: str,
        confidence: float = 1.0,
    ) -> None:
        if category not in CATEGORIES:
            raise ValueError(f"category must be one of {CATEGORIES}, got '{category}'")
        if not 0.0 <= confidence <= 1.0:
            raise ValueError(f"confidence must be in [0.0, 1.0], got {confidence}")
        self.upsert(
            self.COLLECTION,
            [content],
            [doc_id],
            [
                {
                    "doc_id": doc_id,
                    "category": category,
                    "confidence": confidence,
                    "created_at": time.time(),
                }
            ],
        )

    def query_by_category(
        self,
        query: str,
        category: str | None = None,
        n_results: int = 5,
    ) -> list[dict]:
        # Over-fetch to allow re-ranking by time decay, but filter at DB level
        where = {"category": category} if category else None
        results = self.query(
            self.COLLECTION, query, n_results=n_results * 3, where=where
        )
        now = time.time()
        scored = []
        for r in results:
            meta = r["metadata"]
            age_days = (now - meta.get("created_at", now)) / 86400
            decay = TIME_DECAY_FACTOR**age_days
            relevance = meta.get("confidence", 1.0) * decay
            scored.append({**r, "adjusted_relevance": relevance})
        scored.sort(key=lambda x: x["adjusted_relevance"], reverse=True)
        return scored[:n_results]
