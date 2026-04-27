from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

import httpx
import litellm

import app.tools.search.arxiv_tool as arxiv_tool_module


class _MockHTTPState:
    openalex_papers: list[dict] = []
    ss_papers: list[dict] = []
    github_repos: list[dict] = []
    arxiv_papers: list[dict] = []
    pdf_bytes: bytes = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    ss_call_count: int = 0
    ss_rate_limit_on_first: bool = False
    llm_responses: list[str | tuple[str, str]] = []
    llm_call_count: int = 0


class MockArxivResult:
    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, k, v)


def _reset_http_state() -> None:
    _MockHTTPState.openalex_papers = []
    _MockHTTPState.ss_papers = []
    _MockHTTPState.github_repos = []
    _MockHTTPState.arxiv_papers = []
    _MockHTTPState.ss_call_count = 0
    _MockHTTPState.ss_rate_limit_on_first = False
    _MockHTTPState.llm_responses = []
    _MockHTTPState.llm_call_count = 0


@pytest.fixture
def http_mocks(monkeypatch):
    _reset_http_state()

    original_httpx_get = httpx.AsyncClient.get

    async def mock_httpx_get(self, url, **kwargs):
        url_str = str(url)

        if "api.openalex.org" in url_str:
            return MagicMock(
                status_code=200,
                json=lambda: {"results": _MockHTTPState.openalex_papers},
                content=b"",
            )

        if "api.semanticscholar.org" in url_str:
            _MockHTTPState.ss_call_count += 1
            if _MockHTTPState.ss_rate_limit_on_first and _MockHTTPState.ss_call_count == 1:
                return MagicMock(status_code=429, json=lambda: {}, content=b"")
            return MagicMock(
                status_code=200,
                json=lambda: {"data": _MockHTTPState.ss_papers},
                content=b"",
            )

        if "api.github.com" in url_str:
            return MagicMock(
                status_code=200,
                json=lambda: {"items": _MockHTTPState.github_repos},
                content=b"",
            )

        if ".pdf" in url_str:
            return MagicMock(
                status_code=200,
                content=_MockHTTPState.pdf_bytes,
                json=lambda: {},
            )

        return MagicMock(status_code=404, json=lambda: {}, content=b"")

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_httpx_get)

    class MockArxivClient:
        def results(self, search):
            return iter(_MockHTTPState.arxiv_papers)

    class MockArxivSearch:
        def __init__(self, query, max_results, sort_by):
            self.query = query
            self.max_results = max_results

    monkeypatch.setattr(arxiv_tool_module.arxiv, "Client", MockArxivClient)
    monkeypatch.setattr(arxiv_tool_module.arxiv, "Search", MockArxivSearch)

    async def mock_acompletion(*args, **kwargs):
        _MockHTTPState.llm_call_count += 1
        messages = kwargs.get("messages", [])
        user_content = messages[-1].get("content", "").lower() if messages else ""

        response_text = "Mock LLM response"
        for resp in _MockHTTPState.llm_responses:
            if isinstance(resp, tuple):
                pattern, text = resp
                if pattern in user_content:
                    response_text = text
                    break
            else:
                response_text = resp
                break

        class _MockMessage:
            content = response_text

        class _MockChoice:
            message = _MockMessage()

        class _MockUsage:
            prompt_tokens = 10
            completion_tokens = 20

        class _MockResponse:
            choices = [_MockChoice()]
            usage = _MockUsage()

        return _MockResponse()

    monkeypatch.setattr(litellm, "acompletion", mock_acompletion)

    import app.tools.search.paper_reader_tool as prt

    def mock_extract_text(pdf_path: str, max_pages: int = 0) -> str:
        return (
            "Abstract: This is a test paper about neural networks and deep learning.\n\n"
            "Introduction: Neural networks have revolutionised machine learning.\n\n"
            "Section 1: We propose a novel architecture.\n\n"
            "The key formula is: f(x) = wx + b\n\n"
            "Conclusion: Our method achieves state-of-the-art results.\n"
            "This extra text ensures we exceed the 200-character minimum required.\n"
            "Lorem ipsum dolor sit amet, consectetur adipiscing elit. Donec a.\n"
        )

    monkeypatch.setattr(prt, "extract_text_from_pdf", mock_extract_text)

    yield _MockHTTPState

    monkeypatch.setattr(httpx.AsyncClient, "get", original_httpx_get)


@pytest.fixture
def tmp_chromadb(tmp_path):
    return str(tmp_path)


def _base_state(workspace_path: str, project_uuid: str = "test-project") -> dict:
    return {
        "project_uuid": project_uuid,
        "workspace_path": workspace_path,
        "project_topic": "Deep Learning and Neural Networks",
        "hardware_info": {"gpu": "T4", "memory": "16GB"},
        "task_input": "Survey recent papers on neural networks and transformers",
        "agent_name": "deep_survey",
        "messages": [],
        "context_variables": {},
        "current_step": "",
        "step_outputs": {},
        "result": None,
        "retry_count": 0,
        "mode": "execute",
        "token_log": [],
    }


@pytest.mark.asyncio
async def test_deep_survey_full_pipeline(tmp_path, tmp_chromadb, http_mocks, monkeypatch):
    from app.agents.deep_survey import run
    from app.memory.memory_cache import get_paper_memory

    workspace_path = str(tmp_path / "workspaces" / "test-project")
    os.makedirs(workspace_path, exist_ok=True)
    os.makedirs(f"{workspace_path}/.chromadb", exist_ok=True)

    http_mocks.llm_responses = [
        ("queries", json.dumps({"queries": ["neural network deep learning", "transformer attention mechanisms"]})),
        ("math", json.dumps({"formulas": ["\\sigma(x) = \\frac{1}{1+e^{-x}}"]})),
        ("survey", "# Survey Summary\n\nNeural networks and transformers are key."),
    ]

    http_mocks.openalex_papers = [
        {
            "id": "openalex://W111111",
            "title": "Deep Learning for Neural Networks",
            "authorships": [{"author": {"display_name": "John Doe"}}],
            "abstract_inverted_index": {"deep": [0], "learning": [1]},
            "publication_year": 2023,
            "doi": "10.1000/nn123",
            "locations": [{"landing_page_url": "https://arxiv.org/abs/2301.12345", "best_oa_location": {"pdf_url": "https://arxiv.org/pdf/2301.12345.pdf"}}],
            "cited_by_count": 150,
        },
        {
            "id": "openalex://W222222",
            "title": "Attention Mechanisms in Transformers",
            "authorships": [{"author": {"display_name": "Alice Smith"}}],
            "abstract_inverted_index": {"attention": [0], "transformers": [1]},
            "publication_year": 2024,
            "doi": "10.1000/att456",
            "locations": [{"landing_page_url": "https://arxiv.org/abs/2401.67890", "best_oa_location": {"pdf_url": "https://arxiv.org/pdf/2401.67890.pdf"}}],
            "cited_by_count": 89,
        },
    ]

    http_mocks.ss_papers = [
        {
            "paperId": "ss_123",
            "title": "Deep Learning for Neural Networks",
            "authors": [{"name": "John Doe"}],
            "abstract": "Deep learning for neural networks.",
            "year": 2023,
            "url": "https://semanticscholar.org/paper/123",
            "externalIds": {"ArXiv": "2301.12345"},
        },
        {
            "paperId": "ss_789",
            "title": "Graph Neural Networks Survey",
            "authors": [{"name": "Bob Wilson"}],
            "abstract": "Comprehensive survey of GNN methods.",
            "year": 2023,
            "url": "https://semanticscholar.org/paper/789",
            "externalIds": {"ArXiv": "2305.11111"},
        },
    ]

    http_mocks.arxiv_papers = [
        MockArxivResult(
            entry_id="https://arxiv.org/abs/2301.12345",
            title="Deep Learning for Neural Networks",
            authors=["John Doe"],
            summary="Deep learning for neural networks.",
            pdf_url="https://arxiv.org/pdf/2301.12345.pdf",
            published=datetime(2023, 1, 15),
        ),
        MockArxivResult(
            entry_id="https://arxiv.org/abs/2308.99999",
            title="Optimization in Neural Networks",
            authors=["Charlie Brown"],
            summary="New optimization techniques.",
            pdf_url="https://arxiv.org/pdf/2308.99999.pdf",
            published=datetime(2023, 8, 20),
        ),
    ]

    http_mocks.github_repos = [
        {
            "full_name": "ml-research/neural-networks-repo",
            "description": "Implementation of neural network architectures",
            "html_url": "https://github.com/ml-research/neural-networks-repo",
            "stargazers_count": 1200,
            "language": "Python",
            "topics": ["deep-learning", "neural-networks"],
        },
    ]

    state = _base_state(workspace_path)
    result_state = await run(state)

    assert result_state["result"] is not None
    assert result_state["result"]["status"] == "success", result_state["result"].get("error", "")
    assert "Survey complete" in result_state["result"]["output"]["summary"]

    deduped = result_state["context_variables"].get("deduped_papers", [])
    assert len(deduped) == 4, f"Expected 4 deduped papers, got {len(deduped)}"
    arxiv_ids = [p.get("arxiv_id") for p in deduped if p.get("arxiv_id")]
    assert len(arxiv_ids) == len(set(arxiv_ids)), "Duplicate arxiv_ids in deduped list"

    pm = get_paper_memory(workspace_path)
    assert pm.count(pm.COLLECTION) > 0, "No chunks indexed to ChromaDB"

    ws_root = Path(workspace_path).parent.parent
    out_dir = ws_root / state["project_uuid"] / "search_results"
    assert (out_dir / "papers.json").exists()
    assert (out_dir / "survey_summary.md").exists()
    assert (out_dir / "githubs.json").exists()

    papers_file = json.loads((out_dir / "papers.json").read_text())
    assert len(papers_file) == len(deduped)


@pytest.mark.asyncio
async def test_deep_survey_empty_results(tmp_path, tmp_chromadb, http_mocks):
    from app.agents.deep_survey import run

    workspace_path = str(tmp_path / "workspaces" / "empty-project")
    os.makedirs(workspace_path, exist_ok=True)
    os.makedirs(f"{workspace_path}/.chromadb", exist_ok=True)

    http_mocks.llm_responses = [
        ("queries", json.dumps({"queries": ["nonexistent topic xyz123"]})),
        ("survey", "# Empty Survey\n\nNo papers found."),
    ]

    state = _base_state(workspace_path, project_uuid="empty-project")
    result_state = await run(state)

    deduped = result_state["context_variables"].get("deduped_papers", [])
    assert len(deduped) == 0, f"Expected 0 papers, got {len(deduped)}"


@pytest.mark.asyncio
async def test_deep_survey_api_errors(tmp_path, tmp_chromadb, http_mocks, monkeypatch):
    from app.agents.deep_survey import run

    workspace_path = str(tmp_path / "workspaces" / "error-project")
    os.makedirs(workspace_path, exist_ok=True)
    os.makedirs(f"{workspace_path}/.chromadb", exist_ok=True)

    original_httpx_get = httpx.AsyncClient.get

    async def failing_httpx_get(self, url, **kwargs):
        url_str = str(url)
        if "api.openalex.org" in url_str:
            raise httpx.ConnectError("Simulated OpenAlex connection failure")
        if "api.semanticscholar.org" in url_str:
            return MagicMock(
                status_code=200,
                json=lambda: {
                    "data": [
                        {
                            "paperId": "ss_error_test",
                            "title": "Working Paper from SS",
                            "authors": [{"name": "Author Name"}],
                            "abstract": "This paper works despite other source failures.",
                            "year": 2024,
                            "url": "https://example.com",
                            "externalIds": {"ArXiv": "2401.00001"},
                        }
                    ]
                },
                content=b"",
            )
        return await original_httpx_get(self, url, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "get", failing_httpx_get)

    http_mocks.llm_responses = [
        ("queries", json.dumps({"queries": ["test query"]})),
        ("math", json.dumps({"formulas": []})),
        ("survey", "# Error Survey\n\nOnly SS provided data."),
    ]

    http_mocks.arxiv_papers = []

    state = _base_state(workspace_path, project_uuid="error-project")
    result_state = await run(state)

    assert result_state["result"] is not None
    deduped = result_state["context_variables"].get("deduped_papers", [])
    assert len(deduped) >= 1, "Expected at least one paper from the working SS source"


@pytest.mark.asyncio
async def test_deep_survey_rate_limit_handling(http_mocks, monkeypatch):
    from app.tools.search.semantic_scholar_tool import search_papers

    http_mocks.ss_rate_limit_on_first = True
    http_mocks.ss_papers = [
        {
            "paperId": "ss_rate_limit_test",
            "title": "Rate Limit Test Paper",
            "authors": [{"name": "Test Author"}],
            "abstract": "Testing rate limit handling.",
            "year": 2024,
            "url": "https://example.com",
            "externalIds": {"ArXiv": "2401.rate01"},
        },
    ]

    papers = await search_papers("test query", limit=5)

    assert http_mocks.ss_call_count >= 2, f"Expected retry after 429, got {http_mocks.ss_call_count} calls"
    assert len(papers) >= 1
    assert papers[0]["title"] == "Rate Limit Test Paper"


@pytest.mark.asyncio
async def test_deep_survey_multi_turn_dedup(tmp_path, tmp_chromadb, http_mocks):
    from app.agents.deep_survey import run
    from app.memory.memory_cache import get_paper_memory

    workspace_path = str(tmp_path / "workspaces" / "multiturn-project")
    os.makedirs(workspace_path, exist_ok=True)
    os.makedirs(f"{workspace_path}/.chromadb", exist_ok=True)

    shared_paper_oa = {
        "id": "openalex://W999999",
        "title": "Shared Paper",
        "authorships": [{"author": {"display_name": "Shared Author"}}],
        "abstract_inverted_index": {"shared": [0]},
        "publication_year": 2024,
        "doi": "10.1000/shared",
        "locations": [{"landing_page_url": "https://arxiv.org/abs/2401.shared", "best_oa_location": {"pdf_url": "https://arxiv.org/pdf/2401.shared.pdf"}}],
        "cited_by_count": 50,
    }
    new_paper_oa = {
        "id": "openalex://W888888",
        "title": "New Paper",
        "authorships": [{"author": {"display_name": "New Author"}}],
        "abstract_inverted_index": {"new": [0]},
        "publication_year": 2024,
        "doi": "10.1000/new",
        "locations": [{"landing_page_url": "https://arxiv.org/abs/2402.new", "best_oa_location": {"pdf_url": "https://arxiv.org/pdf/2402.new.pdf"}}],
        "cited_by_count": 30,
    }

    http_mocks.openalex_papers = [shared_paper_oa]
    http_mocks.ss_papers = []
    http_mocks.arxiv_papers = [
        MockArxivResult(
            entry_id="https://arxiv.org/abs/2401.shared",
            title="Shared Paper",
            authors=["Shared Author"],
            summary="Shared abstract.",
            pdf_url="https://arxiv.org/pdf/2401.shared.pdf",
            published=datetime(2024, 1, 15),
        ),
    ]
    http_mocks.llm_responses = [
        ("queries", json.dumps({"queries": ["first query"]})),
        ("math", json.dumps({"formulas": []})),
        ("survey", "# First Survey\n\nOne paper."),
    ]

    state1 = _base_state(workspace_path, project_uuid="multiturn-project")
    result1 = await run(state1)
    papers1 = result1["context_variables"].get("deduped_papers", [])
    assert len(papers1) == 1

    pm = get_paper_memory(workspace_path)
    count_after_first = pm.count(pm.COLLECTION)
    assert count_after_first > 0

    http_mocks.openalex_papers = [shared_paper_oa, new_paper_oa]
    http_mocks.arxiv_papers = [
        MockArxivResult(
            entry_id="https://arxiv.org/abs/2401.shared",
            title="Shared Paper",
            authors=["Shared Author"],
            summary="Shared abstract.",
            pdf_url="https://arxiv.org/pdf/2401.shared.pdf",
            published=datetime(2024, 1, 15),
        ),
        MockArxivResult(
            entry_id="https://arxiv.org/abs/2402.new",
            title="New Paper",
            authors=["New Author"],
            summary="New abstract.",
            pdf_url="https://arxiv.org/pdf/2402.new.pdf",
            published=datetime(2024, 2, 20),
        ),
    ]
    http_mocks.llm_responses = [
        ("queries", json.dumps({"queries": ["second query"]})),
        ("math", json.dumps({"formulas": []})),
        ("survey", "# Second Survey\n\nTwo papers."),
    ]

    state2 = _base_state(workspace_path, project_uuid="multiturn-project")
    state2["task_input"] = "More papers on neural networks"
    result2 = await run(state2)
    papers2 = result2["context_variables"].get("deduped_papers", [])

    assert len(papers2) == 2, f"Expected 2 deduped papers, got {len(papers2)}"
    arxiv_ids = [p.get("arxiv_id") for p in papers2 if p.get("arxiv_id")]
    assert len(arxiv_ids) == len(set(arxiv_ids)), "Duplicates found in final deduped list"


@pytest.mark.asyncio
async def test_unified_search_deduplication(http_mocks):
    from app.tools.search.unified_search import search_with_fallback

    http_mocks.openalex_papers = [
        {
            "id": "openalex://W777777",
            "title": "Unique Title",
            "authorships": [],
            "abstract_inverted_index": None,
            "publication_year": 2024,
            "doi": "10.1000/uni",
            "locations": [],
            "cited_by_count": 10,
        },
    ]
    http_mocks.ss_papers = [
        {
            "paperId": "ss_777",
            "title": "Unique Title",
            "authors": [],
            "abstract": None,
            "year": 2024,
            "url": "",
            "externalIds": {"ArXiv": "2401.77777"},
        },
    ]
    http_mocks.arxiv_papers = [
        MockArxivResult(
            entry_id="https://arxiv.org/abs/2401.77777",
            title="Unique Title",
            authors=[],
            summary="",
            pdf_url="",
            published=datetime(2024, 1, 1),
        ),
    ]

    result = await search_with_fallback("dedup test", limit=10)
    papers = result["papers"]
    sources = result["sources_tried"]

    assert len(sources) > 0
    arxiv_ids = [p.get("arxiv_id") for p in papers if p.get("arxiv_id")]
    assert len(arxiv_ids) == len(set(arxiv_ids)), f"Duplicates across sources: {arxiv_ids}"


@pytest.mark.asyncio
async def test_paper_memory_indexing(tmp_path, tmp_chromadb):
    from app.memory.memory_cache import get_paper_memory

    workspace_path = str(tmp_path / "workspaces" / "mem-project")
    os.makedirs(workspace_path, exist_ok=True)
    os.makedirs(f"{workspace_path}/.chromadb", exist_ok=True)

    pm = get_paper_memory(workspace_path)
    content = "The attention mechanism is a key component in transformer models."
    chunks = pm.add_paper(content, "paper_attn", "Attention Paper")

    assert chunks == 1
    assert pm.count(pm.COLLECTION) == 1

    results = pm.query_paper("attention mechanism", n_results=1)
    assert len(results) == 1
    assert "attention" in results[0]["doc"].lower()

    pm.remove_paper("paper_attn")
    assert pm.get_paper_chunks("paper_attn") == []


def test_deduplicate_function():
    from app.agents.deep_survey import _deduplicate

    papers = [
        {"arxiv_id": "1234.56789", "title": "Paper A", "abstract": "A"},
        {"arxiv_id": "1234.56789", "title": "Paper A Dup", "abstract": "A2"},
        {"arxiv_id": "9876.54321", "title": "Paper B", "abstract": "B"},
    ]
    assert len(_deduplicate(papers)) == 2

    papers_no_arxiv = [
        {"arxiv_id": None, "title": "Deep Learning Fundamentals", "abstract": "A"},
        {"arxiv_id": None, "title": "Deep Learning Fundamentals", "abstract": "B"},
        {"arxiv_id": None, "title": "Neural Networks Overview", "abstract": "C"},
    ]
    assert len(_deduplicate(papers_no_arxiv)) == 2

    assert _deduplicate([]) == []

    all_dups = [
        {"arxiv_id": "same", "title": "Same Title", "abstract": "A"},
        {"arxiv_id": "same", "title": "Same Title", "abstract": "B"},
    ]
    assert len(_deduplicate(all_dups)) == 1
