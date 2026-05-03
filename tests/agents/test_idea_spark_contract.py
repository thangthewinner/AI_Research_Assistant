from __future__ import annotations

import pytest

from app.agents.discovery.idea_spark import run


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
async def test_idea_spark_contract_success(monkeypatch):
    async def _load(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "survey_summary": "summary",
                "papers": [{"title": "Paper 1", "authors": "Author A"}],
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
            "context_variables": {
                **s["context_variables"],
                "ideas": [
                    {
                        "title": "I1",
                        "motivation": "M1",
                        "novelty": "N1",
                        "approach": "A1",
                    }
                ],
            },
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

    monkeypatch.setattr("app.agents.discovery.idea_spark._load_survey", _load)
    monkeypatch.setattr("app.agents.discovery.idea_spark._analyze_gaps", _gaps)
    monkeypatch.setattr("app.agents.discovery.idea_spark._generate_ideas", _ideas)
    monkeypatch.setattr("app.agents.discovery.idea_spark._generate_competing_hypotheses", _passthrough)
    monkeypatch.setattr("app.agents.discovery.idea_spark._score_novelty", _passthrough)
    monkeypatch.setattr("app.agents.discovery.idea_spark._novelty_check", _novelty)
    monkeypatch.setattr("app.agents.discovery.idea_spark._write_files", _write)

    out = await run(_base_state())
    result = out["result"]

    assert result["agent_name"] == "idea_spark"
    assert result["status"] == "success"
    assert result["error"] is None
    assert "summary" in result["output"]
    assert "ideas" in result["output"]
    assert "scored_ideas" in result["output"]
    assert result["output"]["num_ideas"] == 1
    assert result["output"]["hypothesis_count"] == 0
    assert "competing_hypotheses" in result["output"]
    assert isinstance(result["references"], list)
    assert len(result["references"]) == 1
    assert isinstance(result["files"], list)
    assert len(result["files"]) == 3


@pytest.mark.asyncio
async def test_idea_spark_contract_failure(monkeypatch):
    async def _fail(s):
        raise ValueError("testing failure")

    monkeypatch.setattr("app.agents.discovery.idea_spark._load_survey", _fail)

    out = await run(_base_state())
    result = out["result"]

    assert result["agent_name"] == "idea_spark"
    assert result["status"] == "failed"
    assert result["error"] is not None
    assert "testing failure" in result["error"]
    assert result["output"] == {}


@pytest.mark.asyncio
async def test_idea_spark_contract_output_keys(monkeypatch):
    async def _load(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "survey_summary": "summary",
                "papers": [],
            },
        }

    async def _null_steps(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "gap_analysis": "gaps",
                "ideas": [],
                "scored_ideas": [],
            },
        }

    async def _passthrough(s):
        return s

    monkeypatch.setattr("app.agents.discovery.idea_spark._load_survey", _load)
    monkeypatch.setattr("app.agents.discovery.idea_spark._analyze_gaps", _null_steps)
    monkeypatch.setattr("app.agents.discovery.idea_spark._generate_ideas", _null_steps)
    monkeypatch.setattr("app.agents.discovery.idea_spark._generate_competing_hypotheses", _passthrough)
    monkeypatch.setattr("app.agents.discovery.idea_spark._score_novelty", _passthrough)
    monkeypatch.setattr("app.agents.discovery.idea_spark._novelty_check", _null_steps)
    monkeypatch.setattr("app.agents.discovery.idea_spark._write_files", _null_steps)

    out = await run(_base_state())
    result = out["result"]

    assert result["status"] == "success"
    expected_keys = {"summary", "ideas", "scored_ideas", "num_ideas", "gap_analysis", "competing_hypotheses", "hypothesis_count"}
    assert expected_keys.issubset(result["output"].keys())
    assert result["output"]["num_ideas"] == 0
    assert result["output"]["hypothesis_count"] == 0
