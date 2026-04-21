from __future__ import annotations
from app.memory.vector_memory import VectorMemory
from app.memory.utils import chunk_by_token_size


class PaperMemory(VectorMemory):
    COLLECTION = "papers"
    CHUNK_SIZE = 4096  # tokens

    def add_paper(self, paper_content: str, paper_id: str, title: str) -> int:
        """Chunk and index paper. Returns number of chunks created."""
        chunks = chunk_by_token_size(paper_content, self.CHUNK_SIZE)
        if not chunks:
            return 0
        docs = [c["content"] for c in chunks]
        ids = [f"{paper_id}_chunk_{c['index']}" for c in chunks]
        metadatas = [
            {"title": title, "paper_id": paper_id, "chunk_index": c["index"]}
            for c in chunks
        ]
        self.upsert(self.COLLECTION, docs, ids, metadatas)
        return len(chunks)

    def query_paper(self, query: str, n_results: int = 5) -> list[dict]:
        """Semantic search across all indexed papers."""
        return self.query(self.COLLECTION, query, n_results)

    def get_paper_chunks(self, paper_id: str) -> list[dict]:
        """Retrieve all chunks for a specific paper by ID prefix."""
        col = self.client.get_or_create_collection(self.COLLECTION)
        results = col.get(where={"paper_id": paper_id})
        return [
            {"doc": d, "metadata": m}
            for d, m in zip(results["documents"], results["metadatas"])
        ]

    def remove_paper(self, paper_id: str) -> None:
        """Remove all chunks for a paper."""
        col = self.client.get_or_create_collection(self.COLLECTION)
        results = col.get(where={"paper_id": paper_id})
        if results["ids"]:
            col.delete(ids=results["ids"])
