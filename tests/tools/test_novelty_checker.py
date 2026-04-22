from __future__ import annotations
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import asyncio


@pytest.mark.asyncio
async def test_check_novelty_no_similar():
    from app.tools.novelty_checker import NoveltyChecker

    mock_embedder = MagicMock(return_value=[[0.1] * 384])
    mock_paper_memory = MagicMock()
    mock_paper_memory.query_paper.return_value = []

    checker = NoveltyChecker(mock_paper_memory, mock_embedder)

    with patch.object(
        checker, "_search_semantic_scholar", new_callable=AsyncMock, return_value=[]
    ):
        with patch.object(
            checker, "_search_arxiv", new_callable=AsyncMock, return_value=[]
        ):
            result = await checker.check_novelty(
                "New Idea", "Completely novel approach"
            )
            assert result["novelty_score"] == 1.0
            assert result["assessment"] == "no comparison data"


@pytest.mark.asyncio
async def test_check_novelty_highly_novel():
    from app.tools.novelty_checker import NoveltyChecker
    import numpy as np

    mock_embedder = MagicMock(return_value=[[0.1] * 384])
    mock_paper_memory = MagicMock()
    mock_paper_memory.query_paper.return_value = []

    checker = NoveltyChecker(mock_paper_memory, mock_embedder)

    with patch.object(
        checker, "_search_semantic_scholar", new_callable=AsyncMock, return_value=[]
    ):
        with patch.object(
            checker, "_search_arxiv", new_callable=AsyncMock, return_value=[]
        ):
            result = await checker.check_novelty("Completely New", "Novel approach")
            assert result["novelty_score"] == 1.0
            assert result["assessment"] == "no comparison data"


@pytest.mark.asyncio
async def test_check_novelty_moderate():
    from app.tools.novelty_checker import NoveltyChecker

    idea_emb = [1.0, 0.0, 0.0] * 128
    similar_emb = [0.5, 0.866025, 0.0] * 128

    mock_embedder = MagicMock(return_value=[idea_emb])
    mock_paper_memory = MagicMock()

    checker = NoveltyChecker(mock_paper_memory, mock_embedder)

    with patch.object(
        checker, "_search_semantic_scholar", new_callable=AsyncMock, return_value=[{"title": "moderately similar", "embedding": similar_emb}]
    ):
        with patch.object(
            checker, "_search_arxiv", new_callable=AsyncMock, return_value=[]
        ):
            result = await checker.check_novelty(
                "Idea", "moderately similar to existing"
            )
            assert 0.4 <= result["novelty_score"] < 0.7


@pytest.mark.asyncio
async def test_fallback_to_paper_memory():
    from app.tools.novelty_checker import NoveltyChecker

    mock_embedder = MagicMock(return_value=[[0.1] * 384])
    mock_paper_memory = MagicMock()
    mock_paper_memory.query_paper.return_value = [
        {"doc": "Existing paper content", "metadata": {}}
    ]

    checker = NoveltyChecker(mock_paper_memory, mock_embedder)

    with patch.object(
        checker,
        "_search_semantic_scholar",
        new_callable=AsyncMock,
        side_effect=Exception("fail"),
    ):
        with patch.object(
            checker,
            "_search_arxiv",
            new_callable=AsyncMock,
            side_effect=Exception("fail"),
        ):
            result = await checker.check_novelty("Idea", "Abstract")
            assert result["similar_papers"] != []
