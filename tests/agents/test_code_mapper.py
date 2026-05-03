from __future__ import annotations

import json

import pytest


def _base_state() -> dict:
    return {
        "project_uuid": "p1",
        "workspace_path": "/tmp/ws/p1",
        "project_topic": "code mapping",
        "hardware_info": {},
        "task_input": "graph attention network",
        "agent_name": "code_mapper",
        "messages": [],
        "context_variables": {},
        "current_step": "",
        "step_outputs": {},
        "result": None,
        "retry_count": 0,
        "token_log": [],
    }


def test_parse_concepts_from_task_input():
    from app.agents.discovery.code_mapper import _parse_concepts

    assert _parse_concepts("gat", {}) == ["gat"]


def test_parse_concepts_from_context():
    from app.agents.discovery.code_mapper import _parse_concepts

    assert _parse_concepts("", {"paper_concepts": ["gat", "transformer"]}) == ["gat", "transformer"]


def test_parse_concepts_single_string():
    from app.agents.discovery.code_mapper import _parse_concepts

    assert _parse_concepts("", {"paper_concepts": "gat"}) == ["gat"]


def test_parse_concepts_from_survey():
    from app.agents.discovery.code_mapper import _parse_concepts

    assert _parse_concepts("", {"survey_summary": "GAT\nTransformer\n"}) == ["GAT", "Transformer"]


def test_parse_concepts_empty():
    from app.agents.discovery.code_mapper import _parse_concepts

    assert _parse_concepts("", {}) == []


@pytest.mark.asyncio
async def test_search_repos_for_concept(monkeypatch):
    from app.agents.discovery.code_mapper import _search_repos_for_concept

    async def mock_search_repos(query, limit=10, github_token=None):
        return [{"repo": "test/gat", "description": "GAT impl", "url": "https://github.com/test/gat", "stars": 100}]

    async def mock_search_code(query, limit=10, github_token=None):
        return [{"repo": "test/gat", "path": "model.py", "url": "https://github.com/test/gat/blob/main/model.py"}]

    monkeypatch.setattr("app.tools.search.github_tool.search_repos", mock_search_repos)
    monkeypatch.setattr("app.tools.search.github_tool.search_github_code", mock_search_code)

    result = await _search_repos_for_concept("graph attention network")
    assert result["concept"] == "graph attention network"
    assert len(result["repos"]) == 1
    assert result["repos"][0]["repo"] == "test/gat"
    assert len(result["code_results"]) == 1


@pytest.mark.asyncio
async def test_extract_code_notes_with_llm(monkeypatch):
    from app.agents.discovery.code_mapper import _extract_code_notes

    monkeypatch.setattr(
        "app.agents.discovery.code_mapper.load_prompt",
        lambda a, n: {"system": "s", "user_template": "c: {concept}\nr: {repos}\nc: {code_results}"},
    )
    monkeypatch.setattr(
        "app.agents.discovery.code_mapper.format_prompt",
        lambda p, **k: {"system": p["system"], "user": p["user_template"].format(**k)},
    )
    async def mock_llm_call(m, s, u):
        return (
            '{"implementations": [{"repo": "test/gat", "file_path": "gat.py", '
            '"function": "GATLayer", "key_code": "class GATLayer(...)", '
            '"description": "GAT layer"}], "key_functions": ["GATLayer"]}'
        )

    monkeypatch.setattr("app.agents.discovery.code_mapper.llm_call", mock_llm_call)
    monkeypatch.setattr(
        "app.agents.discovery.code_mapper.get_settings",
        lambda: type("Settings", (), {"llm_model_fast": "openai/gpt-4o-mini"})(),
    )

    concept_results = [{
        "concept": "graph attention network",
        "repos": [{"repo": "test/gat", "description": "GAT impl", "url": "https://github.com/test/gat"}],
        "code_results": [{"repo": "test/gat", "path": "gat.py"}],
    }]

    notes = await _extract_code_notes(concept_results)
    assert len(notes) == 1
    assert notes[0]["concept_name"] == "graph attention network"
    assert len(notes[0]["implementations"]) == 1
    assert notes[0]["implementations"][0]["function"] == "GATLayer"
    assert "extracted_at" in notes[0]


@pytest.mark.asyncio
async def test_save_code_notes_creates_files(tmp_path, monkeypatch):
    from app.agents.discovery.code_mapper import _save_code_notes

    monkeypatch.setattr("app.agents.discovery.code_mapper.workspace_root", lambda ws: str(tmp_path))

    notes = [{
        "concept_id": "graph_attention_network",
        "concept_name": "Graph Attention Network",
        "repos_found": [],
        "implementations": [],
        "extracted_at": "2024-01-01T00:00:00",
    }]

    state = _base_state()
    state["workspace_path"] = str(tmp_path)
    saved = await _save_code_notes(state, notes)
    assert len(saved) == 1
    assert "code_notes/graph_attention_network.json" in saved[0]

    notes_path = tmp_path / "p1" / "code_notes" / "graph_attention_network.json"
    assert notes_path.exists()
    data = json.loads(notes_path.read_text())
    assert data["concept_id"] == "graph_attention_network"
    assert data["concept_name"] == "Graph Attention Network"


@pytest.mark.asyncio
async def test_run_success_flow(monkeypatch):
    from app.agents.discovery.code_mapper import run

    calls = []

    def mock_parse(task_input, context_variables):
        calls.append("parse")
        return ["gat"]

    async def mock_search(c, github_token=None):
        calls.append("search")
        return {"concept": c, "repos": [], "code_results": []}

    async def mock_extract(results):
        calls.append("extract")
        return [{"concept_id": "gat", "concept_name": "GAT", "repos_found": [], "implementations": [], "extracted_at": "2024-01-01"}]

    async def mock_save(state, notes):
        calls.append("save")
        return ["code_notes/gat.json"]

    monkeypatch.setattr("app.agents.discovery.code_mapper._parse_concepts", mock_parse)
    monkeypatch.setattr("app.agents.discovery.code_mapper._search_repos_for_concept", mock_search)
    monkeypatch.setattr("app.agents.discovery.code_mapper._extract_code_notes", mock_extract)
    monkeypatch.setattr("app.agents.discovery.code_mapper._save_code_notes", mock_save)

    out = await run(_base_state())
    assert out["result"]["status"] == "success"
    assert "Code mapper complete" in out["result"]["output"]["summary"]
    assert len(out["result"]["files"]) == 1
    assert calls == ["parse", "search", "extract", "save"]


@pytest.mark.asyncio
async def test_run_failure_handling(monkeypatch):
    from app.agents.discovery.code_mapper import run

    def mock_fail(task_input, context_variables):
        raise ValueError("Simulated error")

    monkeypatch.setattr("app.agents.discovery.code_mapper._parse_concepts", mock_fail)

    out = await run(_base_state())
    assert out["result"]["status"] == "failed"
    assert "Simulated error" in out["result"]["error"]


@pytest.mark.asyncio
async def test_run_no_concepts():
    from app.agents.discovery.code_mapper import run

    state = _base_state()
    state["task_input"] = ""
    state["context_variables"] = {}
    out = await run(state)
    assert out["result"]["status"] == "failed"
    assert "No concepts found" in out["result"]["error"]


def test_registration():
    from app.agents import registry

    fn = registry.get("code_mapper")
    assert fn is not None
