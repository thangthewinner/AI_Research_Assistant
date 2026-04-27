from __future__ import annotations

import pytest

from app.agents.idea_spark import run


def _base_state() -> dict:
    return {
        "project_uuid": "p1",
        "workspace_path": "/tmp/ws/p1",
        "project_topic": "graph learning",
        "hardware_info": {},
        "task_input": "generate ideas",
        "agent_name": "idea_spark",
        "messages": [],
        "context_variables": {},
        "current_step": "",
        "step_outputs": {},
        "result": None,
        "retry_count": 0,
    }


@pytest.mark.asyncio
async def test_idea_spark_success_flow(monkeypatch):
    async def _load(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "survey_summary": "summary",
            },
        }

    async def _gaps(s):
        return {
            **s,
            "context_variables": {**s["context_variables"], "gap_analysis": "gaps"},
        }

    async def _ideas(s):
        return {
            **s,
            "context_variables": {**s["context_variables"], "ideas": [{"title": "I1"}]},
        }

    async def _novelty(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "scored_ideas": [{"title": "I1", "novelty_score": 0.8}],
            },
        }

    async def _write(s):
        return s

    async def _passthrough(s):
        return s

    monkeypatch.setattr("app.agents.idea_spark._load_survey", _load)
    monkeypatch.setattr("app.agents.idea_spark._analyze_gaps", _gaps)
    monkeypatch.setattr("app.agents.idea_spark._generate_ideas", _ideas)
    monkeypatch.setattr("app.agents.idea_spark._generate_competing_hypotheses", _passthrough)
    monkeypatch.setattr("app.agents.idea_spark._score_novelty", _passthrough)
    monkeypatch.setattr("app.agents.idea_spark._novelty_check", _novelty)
    monkeypatch.setattr("app.agents.idea_spark._write_files", _write)

    out = await run(_base_state())
    assert out["result"]["status"] == "success"
    assert "Generated" in out["result"]["output"]["summary"]
