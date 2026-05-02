from __future__ import annotations

import pytest

from app.agents.discovery.deep_survey import run


def _base_state() -> dict:
    return {
        "project_uuid": "p1",
        "workspace_path": "/tmp/ws/p1",
        "project_topic": "graph learning",
        "hardware_info": {},
        "task_input": "survey latest papers",
        "agent_name": "deep_survey",
        "messages": [],
        "context_variables": {},
        "current_step": "",
        "step_outputs": {},
        "result": None,
        "retry_count": 0,
    }


@pytest.mark.asyncio
async def test_deep_survey_success_flow(monkeypatch):
    async def _plan(s):
        return {**s, "context_variables": {**s["context_variables"], "queries": ["q1"]}}

    async def _search(s):
        papers = [
            {"arxiv_id": "1", "title": "A", "abstract": "x"},
            {"arxiv_id": "1", "title": "A", "abstract": "x"},
        ]
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "raw_papers": papers,
                "github_repos": [],
            },
        }

    async def _index(s):
        return s

    async def _verify(s):
        return s

    async def _synth(s):
        return {
            **s,
            "context_variables": {**s["context_variables"], "survey_summary": "ok"},
        }

    async def _write(s):
        return s

    monkeypatch.setattr("app.agents.discovery.deep_survey._plan_search", _plan)
    monkeypatch.setattr("app.agents.discovery.deep_survey._parallel_search", _search)
    monkeypatch.setattr("app.agents.discovery.deep_survey._index_papers", _index)
    monkeypatch.setattr("app.agents.discovery.deep_survey._verify_citations", _verify)
    monkeypatch.setattr("app.agents.discovery.deep_survey._synthesize", _synth)
    monkeypatch.setattr("app.agents.discovery.deep_survey._write_files", _write)

    out = await run(_base_state())
    assert out["result"]["status"] == "success"
    assert "Survey Results" in out["result"]["output"]["summary"]
    assert len(out["result"]["files"]) == 3