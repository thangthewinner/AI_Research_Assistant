from __future__ import annotations
import time
from unittest.mock import patch
import pytest
from app.memory.research_memory import ResearchMemory, CATEGORIES, TIME_DECAY_FACTOR


def test_add_valid_categories(tmp_chromadb):
    """All 3 categories work without error."""
    research_mem = ResearchMemory(tmp_chromadb)

    for category in CATEGORIES:
        # Should not raise
        research_mem.add("test content", f"id_{category}", category)

    # Should have 3 entries
    assert research_mem.count("research") == 3


def test_add_invalid_category(tmp_chromadb):
    """ValueError on invalid category."""
    research_mem = ResearchMemory(tmp_chromadb)

    with pytest.raises(ValueError, match="category must be one of"):
        research_mem.add("test", "id1", "invalid_category")


def test_add_invalid_confidence(tmp_chromadb):
    """ValueError on invalid confidence."""
    research_mem = ResearchMemory(tmp_chromadb)

    with pytest.raises(ValueError, match="confidence must be in"):
        research_mem.add("test", "id1", "ideation", -0.5)

    with pytest.raises(ValueError, match="confidence must be in"):
        research_mem.add("test", "id1", "ideation", 1.5)


def test_query_no_category_filter(tmp_chromadb):
    """Returns results from all categories."""
    research_mem = ResearchMemory(tmp_chromadb)

    # Add content to each category
    research_mem.add("ideation content", "id1", "ideation")
    research_mem.add("experiment content", "id2", "experiment")
    research_mem.add("writing content", "id3", "writing")

    # Query without category filter
    results = research_mem.query_by_category("content", n_results=10)

    # Should get results from all categories
    assert len(results) == 3

    categories_found = {r["metadata"]["category"] for r in results}
    assert categories_found == set(CATEGORIES)


def test_query_with_category_filter(tmp_chromadb):
    """Only specified category results returned."""
    research_mem = ResearchMemory(tmp_chromadb)

    # Add content to each category
    research_mem.add("ideation content", "id1", "ideation")
    research_mem.add("experiment content", "id2", "experiment")
    research_mem.add("writing content", "id3", "writing")

    # Query with category filter
    results = research_mem.query_by_category(
        "content", category="ideation", n_results=10
    )

    # Should only get ideation results
    assert len(results) == 1
    assert results[0]["metadata"]["category"] == "ideation"
    assert results[0]["metadata"]["doc_id"] == "id1"


def test_time_decay(tmp_chromadb):
    """Newer doc scores higher than identical older doc."""
    research_mem = ResearchMemory(tmp_chromadb)

    # Mock time.time to control ages
    fixed_time = 1000000.0  # Some fixed timestamp

    with patch("time.time", return_value=fixed_time):
        # Add older document
        research_mem.add("test content", "old_doc", "ideation", confidence=1.0)

    with patch("time.time", return_value=fixed_time + 86400):  # 1 day later
        # Add newer document with same content
        research_mem.add("test content", "new_doc", "ideation", confidence=1.0)

        # Query should return newer doc first (higher adjusted_relevance)
        results = research_mem.query_by_category("test content", n_results=2)

    assert len(results) == 2    # First result should be the newer doc
    assert results[0]["metadata"]["doc_id"] == "new_doc"
    assert results[1]["metadata"]["doc_id"] == "old_doc"

    # Newer doc should have higher adjusted_relevance
    assert results[0]["adjusted_relevance"] > results[1]["adjusted_relevance"]


def test_confidence_weighting(tmp_chromadb):
    """High-confidence doc scores above low-confidence doc."""
    research_mem = ResearchMemory(tmp_chromadb)

    # Same age, different confidence
    research_mem.add("high confidence content", "high_id", "ideation", confidence=1.0)
    research_mem.add("high confidence content", "low_id", "ideation", confidence=0.5)

    results = research_mem.query_by_category("high confidence content", n_results=2)

    assert len(results) == 2
    # High confidence should come first
    assert results[0]["metadata"]["doc_id"] == "high_id"
    assert results[1]["metadata"]["doc_id"] == "low_id"

    assert results[0]["adjusted_relevance"] > results[1]["adjusted_relevance"]


def test_adjusted_relevance_present(tmp_chromadb):
    """Each result has adjusted_relevance key."""
    research_mem = ResearchMemory(tmp_chromadb)
    research_mem.add("test content", "test_id", "ideation")

    results = research_mem.query_by_category("test", n_results=1)

    assert len(results) == 1
    assert "adjusted_relevance" in results[0]
    assert isinstance(results[0]["adjusted_relevance"], float)
