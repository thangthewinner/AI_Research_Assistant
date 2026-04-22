from __future__ import annotations
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.mark.asyncio
async def test_search_arxiv_returns_list():
    from app.tools.search.arxiv_tool import search_arxiv

    mock_result = MagicMock()
    mock_result.entry_id = "http://arxiv.org/abs/2310.12345"
    mock_result.title = "Test Paper"
    mock_result.authors = [MagicMock(__str__=lambda s: "Author One")]
    mock_result.summary = "This is an abstract"
    mock_result.pdf_url = "http://arxiv.org/pdf/2310.12345"
    mock_result.published = MagicMock(year=2023, isoformat=lambda: "2023-10-01")

    mock_client = MagicMock()
    mock_client.results.return_value = [mock_result]

    with patch("app.tools.search.arxiv_tool.arxiv.Client", return_value=mock_client):
        results = search_arxiv("test query", max_results=5)
        assert isinstance(results, list)
        assert len(results) == 1
        assert results[0]["title"] == "Test Paper"
        assert "arxiv_id" in results[0]


@pytest.mark.asyncio
async def test_search_arxiv_empty():
    from app.tools.search.arxiv_tool import search_arxiv

    mock_client = MagicMock()
    mock_client.results.return_value = []

    with patch("app.tools.search.arxiv_tool.arxiv.Client", return_value=mock_client):
        results = search_arxiv("test query")
        assert results == []


@pytest.mark.asyncio
async def test_search_papers_success():
    from app.tools.search.semantic_scholar_tool import search_papers

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "data": [
            {
                "paperId": "paper123",
                "title": "Test Paper",
                "abstract": "An abstract",
                "year": 2023,
                "authors": [{"name": "Author One"}],
                "externalIds": {"ArXiv": "2310.12345"},
                "url": "http://example.com",
            }
        ]
    }

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        mock_client_cls.return_value.__aenter__.return_value = mock_client

        results = await search_papers("test query")
        assert isinstance(results, list)
        assert len(results) == 1
        assert results[0]["title"] == "Test Paper"


@pytest.mark.asyncio
async def test_search_papers_api_failure():
    from app.tools.search.semantic_scholar_tool import search_papers

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get.return_value = MagicMock(status_code=500)
        mock_client_cls.return_value.__aenter__.return_value = mock_client

        results = await search_papers("test query")
        assert results == []


@pytest.mark.asyncio
async def test_search_repos_success():
    from app.tools.search.github_tool import search_repos

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "items": [
            {
                "full_name": "owner/repo",
                "description": "A test repo",
                "html_url": "http://github.com/owner/repo",
                "stargazers_count": 100,
                "language": "Python",
                "topics": ["ml", "ai"],
            }
        ]
    }

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        mock_client_cls.return_value.__aenter__.return_value = mock_client

        results = await search_repos("test query")
        assert isinstance(results, list)
        assert len(results) == 1
        assert results[0]["repo"] == "owner/repo"
        assert results[0]["stars"] == 100
