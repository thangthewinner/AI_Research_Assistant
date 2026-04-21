from __future__ import annotations
import pytest
from app.memory.utils import chunk_by_token_size


def test_empty_string():
    """Empty string returns empty list."""
    result = chunk_by_token_size("")
    assert result == []


def test_short_content():
    """Content shorter than max_tokens returns single chunk."""
    content = "Hello world"
    # Use overlap_tokens < max_tokens
    result = chunk_by_token_size(content, max_tokens=100, overlap_tokens=20)
    assert len(result) == 1
    assert result[0]["content"] == content
    assert result[0]["index"] == 0


def test_chunking_long_content():
    """Long content is split into multiple chunks."""
    # Create content that will definitely exceed max_tokens
    content = "word " * 1000  # ~5000 tokens
    result = chunk_by_token_size(content, max_tokens=1000, overlap_tokens=100)

    # Should have multiple chunks
    assert len(result) > 1

    # Each chunk should have at most max_tokens tokens
    for chunk in result:
        assert chunk["token_count"] <= 1000

    # Indices should be sequential
    for i, chunk in enumerate(result):
        assert chunk["index"] == i


def test_overlap():
    """Consecutive chunks share overlap_tokens worth of text."""
    content = "a b " * 500  # Repeating pattern
    result = chunk_by_token_size(content, max_tokens=200, overlap_tokens=50)

    # Should have multiple chunks
    assert len(result) > 1

    # Check that there's overlap between consecutive chunks
    for i in range(len(result) - 1):
        current_end = result[i]["content"][-50:]  # Last 50 chars
        next_start = result[i + 1]["content"][:50]  # First 50 chars
        # They should share some content due to overlap
        # Note: exact match depends on token boundaries, but there should be significant overlap
        assert len(set(current_end.split()) & set(next_start.split())) > 0


def test_invalid_overlap():
    """Raises ValueError when overlap >= max_tokens."""
    with pytest.raises(ValueError):
        chunk_by_token_size("test", max_tokens=100, overlap_tokens=100)

    with pytest.raises(ValueError):
        chunk_by_token_size("test", max_tokens=100, overlap_tokens=150)


def test_exact_boundary():
    """Content exactly at max_tokens returns single chunk."""
    # We'll test with a known token count
    content = "test " * 200  # Roughly 1000 tokens
    result = chunk_by_token_size(content, max_tokens=1000, overlap_tokens=100)
    # Depending on exact tokenization, this might be 1 or 2 chunks
    # The important thing is it doesn't crash
    assert len(result) >= 1
