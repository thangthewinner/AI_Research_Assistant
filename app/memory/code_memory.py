from __future__ import annotations
from app.memory.vector_memory import VectorMemory


class CodeMemory(VectorMemory):
    COLLECTION = "code_snippets"

    def add_snippet(
        self,
        code: str,
        snippet_id: str,
        repo: str,
        file_path: str,
        language: str = "python",
    ) -> None:
        """Add a code snippet to the memory."""
        self.upsert(
            self.COLLECTION,
            [code],
            [snippet_id],
            [{"repo": repo, "file_path": file_path, "language": language}],
        )

    def query_snippet(self, query: str, n_results: int = 5) -> list[dict]:
        """Query for similar code snippets."""
        return self.query(self.COLLECTION, query, n_results)

    def remove_snippet(self, snippet_id: str) -> None:
        """Remove a code snippet by ID."""
        self.delete(self.COLLECTION, [snippet_id])
