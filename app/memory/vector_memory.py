from __future__ import annotations
from app.core.config import get_settings


class VectorMemory:
    def __init__(
        self, project_path: str, embedding_model: str = "text-embedding-3-small"
    ):
        """
        Args:
            project_path: Absolute path to project workspace, e.g. workspaces/{uuid}
            embedding_model: OpenAI embedding model name for primary embedder
        """
        import chromadb

        self.client = chromadb.PersistentClient(path=f"{project_path}/.chromadb")

        try:
            from openai import OpenAI

            oai = OpenAI()  # reads OPENAI_API_KEY from env
            self._embed_fn = lambda texts: [
                e.embedding
                for e in oai.embeddings.create(input=texts, model=embedding_model).data
            ]
        except Exception:
            from chromadb.utils.embedding_functions import (
                SentenceTransformerEmbeddingFunction,
            )

            st_fn = SentenceTransformerEmbeddingFunction(model_name="all-MiniLM-L6-v2")
            self._embed_fn = st_fn

    def upsert(
        self,
        collection: str,
        docs: list[str],
        ids: list[str],
        metadatas: list[dict] | None = None,
    ) -> None:
        """Upsert documents into the specified collection."""
        # Compute embeddings
        embeddings = self._embed_fn(docs)

        # Get or create collection
        col = self.client.get_or_create_collection(collection)

        # Upsert documents
        col.upsert(
            embeddings=embeddings,
            documents=docs,
            ids=ids,
            metadatas=metadatas,
        )

    def query(
        self,
        collection: str,
        query_text: str,
        n_results: int = 5,
        where: dict | None = None,
    ) -> list[dict]:
        """
        Query the specified collection for similar documents.

        Returns list of dicts with keys: 'doc', 'metadata', 'distance'
        """
        # Compute query embedding
        query_embedding = self._embed_fn([query_text])[0]

        # Get collection
        col = self.client.get_or_create_collection(collection)

        # Build query arguments
        query_args = {
            "query_embeddings": [query_embedding],
            "n_results": n_results,
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            query_args["where"] = where

        # Query
        results = col.query(**query_args)

        # Format results
        formatted_results = []
        if results["documents"] and results["documents"][0]:
            for i, doc in enumerate(results["documents"][0]):
                formatted_results.append(
                    {
                        "doc": doc,
                        "metadata": results["metadatas"][0][i]
                        if results["metadatas"] and results["metadatas"][0]
                        else {},
                        "distance": results["distances"][0][i]
                        if results["distances"] and results["distances"][0]
                        else 0.0,
                    }
                )

        return formatted_results

    def delete(
        self,
        collection: str,
        ids: list[str],
    ) -> None:
        """Delete documents by ID from the specified collection."""
        col = self.client.get_or_create_collection(collection)
        col.delete(ids=ids)

    def count(self, collection: str) -> int:
        """Return the number of documents in the collection."""
        col = self.client.get_or_create_collection(collection)
        return col.count()
