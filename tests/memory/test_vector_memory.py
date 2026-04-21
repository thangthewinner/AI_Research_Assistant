from __future__ import annotations
import pytest
from app.memory.vector_memory import VectorMemory


@pytest.fixture
def vector_mem(tmp_chromadb):
    """VectorMemory fixture using temporary ChromaDB path."""
    return VectorMemory(tmp_chromadb)


def test_upsert_and_query(vector_mem):
    """Upsert 3 docs, query returns relevant result."""
    docs = ["hello world", "machine learning", "artificial intelligence"]
    ids = ["1", "2", "3"]

    # Upsert documents
    vector_mem.upsert("test_collection", docs, ids)

    # Query for similar content
    results = vector_mem.query("test_collection", "AI", n_results=2)

    # Should return results
    assert len(results) > 0
    # Each result should have doc and metadata
    for result in results:
        assert "doc" in result
        assert "metadata" in result


def test_upsert_with_metadata(vector_mem):
    """Metadata round-trips correctly."""
    docs = ["test document"]
    ids = ["doc1"]
    metadatas = [{"source": "test", "author": "AI"}]

    vector_mem.upsert("test_collection", docs, ids, metadatas)

    results = vector_mem.query("test_collection", "test", n_results=1)

    assert len(results) == 1
    assert results[0]["metadata"]["source"] == "test"
    assert results[0]["metadata"]["author"] == "AI"


def test_query_empty_collection(vector_mem):
    """Query on empty collection returns empty list."""
    results = vector_mem.query("empty_collection", "anything")
    assert results == []


def test_upsert_idempotent(vector_mem):
    """Same IDs overwrite existing documents."""
    docs_v1 = ["first version"]
    docs_v2 = ["second version"]
    ids = ["same_id"]

    # Upsert first version
    vector_mem.upsert("test_collection", docs_v1, ids)
    count_after_first = vector_mem.count("test_collection")

    # Upsert second version with same ID
    vector_mem.upsert("test_collection", docs_v2, ids)
    count_after_second = vector_mem.count("test_collection")

    # Count should remain the same (1)
    assert count_after_first == 1
    assert count_after_second == 1


def test_delete(vector_mem):
    """Delete removes documents from query results."""
    docs = ["document to delete"]
    ids = ["to_delete"]

    # Add document
    vector_mem.upsert("test_collection", docs, ids)
    assert vector_mem.count("test_collection") == 1

    # Delete document
    vector_mem.delete("test_collection", ids)
    assert vector_mem.count("test_collection") == 0

    # Query should return empty
    results = vector_mem.query("test_collection", "document")
    assert results == []


def test_count(vector_mem):
    """Count returns correct number of documents."""
    # Start with empty collection
    assert vector_mem.count("test_collection") == 0

    # Add 3 documents
    docs = ["doc1", "doc2", "doc3"]
    ids = ["1", "2", "3"]
    vector_mem.upsert("test_collection", docs, ids)
    assert vector_mem.count("test_collection") == 3

    # Delete 1 document
    vector_mem.delete("test_collection", ["1"])
    assert vector_mem.count("test_collection") == 2
