from __future__ import annotations
import pytest
from app.memory.paper_memory import PaperMemory


def test_add_paper_single_chunk(tmp_chromadb):
    """Short paper → 1 chunk, count=1."""
    paper_mem = PaperMemory(tmp_chromadb)
    content = "This is a short paper."
    paper_id = "paper1"
    title = "Test Paper"

    chunks_added = paper_mem.add_paper(content, paper_id, title)

    assert chunks_added == 1
    assert paper_mem.count("papers") == 1


def test_add_paper_multi_chunk(tmp_chromadb):
    """Long paper → N chunks, all indexed."""
    paper_mem = PaperMemory(tmp_chromadb)
    # Create content that will be split into multiple chunks
    content = "word " * 5000  # Enough to exceed 4096 tokens
    paper_id = "paper2"
    title = "Long Paper"

    chunks_added = paper_mem.add_paper(content, paper_id, title)

    assert chunks_added > 1
    assert paper_mem.count("papers") == chunks_added


def test_query_paper(tmp_chromadb):
    """Query returns relevant paper chunk."""
    paper_mem = PaperMemory(tmp_chromadb)
    content = "The attention mechanism is a key component in transformer models."
    paper_id = "paper3"
    title = "Attention Paper"

    paper_mem.add_paper(content, paper_id, title)

    results = paper_mem.query_paper("attention mechanism", n_results=1)

    assert len(results) == 1
    assert "attention mechanism" in results[0]["doc"].lower()


def test_get_paper_chunks(tmp_chromadb, monkeypatch):
    """Returns all chunks for a specific paper_id."""
    paper_mem = PaperMemory(tmp_chromadb)
    content = "Chunk one. Chunk two."
    paper_id = "paper4"
    title = "Chunked Paper"

    def mock_chunk(text, size):
        return [
            {"index": 0, "content": "Chunk one."},
            {"index": 1, "content": "Chunk two."}
        ]
    import app.memory.paper_memory
    monkeypatch.setattr(app.memory.paper_memory, "chunk_by_token_size", mock_chunk)

    paper_mem.add_paper(content, paper_id, title)

    chunks = paper_mem.get_paper_chunks(paper_id)

    assert len(chunks) == 2
    assert chunks[0]["metadata"]["paper_id"] == paper_id
    assert chunks[1]["metadata"]["paper_id"] == paper_id
    assert chunks[0]["metadata"]["chunk_index"] == 0
    assert chunks[1]["metadata"]["chunk_index"] == 1


def test_remove_paper(tmp_chromadb):
    """After removal, query returns nothing for that paper."""
    paper_mem = PaperMemory(tmp_chromadb)
    content = "Paper to be removed."
    paper_id = "paper5"
    title = "Removable Paper"

    paper_mem.add_paper(content, paper_id, title)
    assert paper_mem.count("papers") > 0

    paper_mem.remove_paper(paper_id)

    # After removal, count should be 0 for that paper
    # Note: count() returns total in collection, so we check by querying
    chunks = paper_mem.get_paper_chunks(paper_id)
    assert len(chunks) == 0


def test_add_empty_paper(tmp_chromadb):
    """Empty paper returns 0, no error."""
    paper_mem = PaperMemory(tmp_chromadb)
    content = ""
    paper_id = "paper6"
    title = "Empty Paper"

    chunks_added = paper_mem.add_paper(content, paper_id, title)

    assert chunks_added == 0
    assert paper_mem.count("papers") == 0


def test_metadata_integrity(tmp_chromadb):
    """Title, paper_id, chunk_index preserved in metadata."""
    paper_mem = PaperMemory(tmp_chromadb)
    content = "Test content."
    paper_id = "paper7"
    title = "Integrity Paper"

    paper_mem.add_paper(content, paper_id, title)

    results = paper_mem.query_paper("test", n_results=1)

    assert len(results) == 1
    meta = results[0]["metadata"]
    assert meta["title"] == title
    assert meta["paper_id"] == paper_id
    assert meta["chunk_index"] == 0
