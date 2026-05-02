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

    monkeypatch.setattr("app.agents.discovery.idea_spark._load_survey", _load)
    monkeypatch.setattr("app.agents.discovery.idea_spark._analyze_gaps", _gaps)
    monkeypatch.setattr("app.agents.discovery.idea_spark._generate_ideas", _ideas)
    monkeypatch.setattr("app.agents.discovery.idea_spark._generate_competing_hypotheses", _passthrough)
    monkeypatch.setattr("app.agents.discovery.idea_spark._score_novelty", _passthrough)
    monkeypatch.setattr("app.agents.discovery.idea_spark._novelty_check", _novelty)
    monkeypatch.setattr("app.agents.discovery.idea_spark._write_files", _write)

    out = await run(_base_state())
    assert out["result"]["status"] == "success"
    assert "## Idea 1: I1" in out["result"]["output"]["summary"]
    assert "# Research Ideas (1 ideas, 0 hypotheses)" in out["result"]["output"]["summary"]


@pytest.mark.asyncio
async def test_idea_spark_empty_ideas_fallback(monkeypatch):
    """Empty scored_ideas → fallback message."""
    async def _load(s):
        return {**s, "context_variables": {**s["context_variables"], "survey_summary": "summary"}}
    async def _empty(s):
        return {**s, "context_variables": {**s["context_variables"], "scored_ideas": []}}
    async def _write(s):
        return s

    monkeypatch.setattr("app.agents.discovery.idea_spark._load_survey", _load)
    monkeypatch.setattr("app.agents.discovery.idea_spark._analyze_gaps", _empty)
    monkeypatch.setattr("app.agents.discovery.idea_spark._generate_ideas", _empty)
    monkeypatch.setattr("app.agents.discovery.idea_spark._generate_competing_hypotheses", _empty)
    monkeypatch.setattr("app.agents.discovery.idea_spark._score_novelty", _empty)
    monkeypatch.setattr("app.agents.discovery.idea_spark._novelty_check", _empty)
    monkeypatch.setattr("app.agents.discovery.idea_spark._write_files", _write)

    out = await run(_base_state())
    assert out["result"]["status"] == "success"
    assert out["result"]["output"]["summary"] == (
        "No research ideas were generated. Try refining your survey or topic."
    )
    assert out["result"]["output"]["ideas"] == []
    assert out["result"]["output"]["scored_ideas"] == []


@pytest.mark.asyncio
async def test_idea_spark_none_title_fallback(monkeypatch):
    """None title → 'Untitled idea' fallback."""
    async def _load(s):
        return {**s, "context_variables": {**s["context_variables"], "survey_summary": "summary"}}
    async def _passthrough(s):
        return s
    async def _novelty(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "scored_ideas": [
                    {"title": None, "motivation": "m", "approach": "a"}
                ],
            },
        }
    async def _write(s):
        return s

    monkeypatch.setattr("app.agents.discovery.idea_spark._load_survey", _load)
    monkeypatch.setattr("app.agents.discovery.idea_spark._analyze_gaps", _passthrough)
    monkeypatch.setattr("app.agents.discovery.idea_spark._generate_ideas", _passthrough)
    monkeypatch.setattr("app.agents.discovery.idea_spark._generate_competing_hypotheses", _passthrough)
    monkeypatch.setattr("app.agents.discovery.idea_spark._score_novelty", _passthrough)
    monkeypatch.setattr("app.agents.discovery.idea_spark._novelty_check", _novelty)
    monkeypatch.setattr("app.agents.discovery.idea_spark._write_files", _write)

    out = await run(_base_state())
    assert out["result"]["status"] == "success"
    assert "## Idea 1: Untitled idea" in out["result"]["output"]["summary"]
