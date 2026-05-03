from __future__ import annotations

import pytest

from app.agents.common.contracts import AgentResult
from app.agents.analysis.data_analysis import run


def _base_state() -> dict:
    return {
        "project_uuid": "p1",
        "workspace_path": "/tmp/ws/p1",
        "project_topic": "graph learning",
        "hardware_info": {},
        "task_input": "data.csv",
        "agent_name": "data_analysis",
        "messages": [],
        "context_variables": {},
        "current_step": "",
        "step_outputs": {},
        "result": None,
        "retry_count": 0,
    }


@pytest.mark.asyncio
async def test_run_produces_valid_agent_result(monkeypatch):
    async def _read(s):
        return s

    async def _plan(s):
        return s

    async def _exec(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "section_outputs": [{"section": "overview", "success": True}],
            },
        }

    async def _write(s):
        return s

    monkeypatch.setattr("app.agents.analysis.data_analysis._read_dataset", _read)
    monkeypatch.setattr("app.agents.analysis.data_analysis._plan_analysis", _plan)
    monkeypatch.setattr("app.agents.analysis.data_analysis._execute_sections", _exec)
    monkeypatch.setattr("app.agents.analysis.data_analysis._write_report", _write)

    out = await run(_base_state())
    result = out["result"]

    assert result is not None
    agent_result = AgentResult(**result)
    assert agent_result.agent_name == "data_analysis"
    assert agent_result.status == "success"
    assert "summary" in agent_result.output
    assert "analysis_results" in agent_result.output
    assert agent_result.files == ["deliverables/eda_report.md", "deliverables/stats.json"]
    assert agent_result.error is None


@pytest.mark.asyncio
async def test_run_failure_produces_valid_agent_result(monkeypatch):
    async def _read_fail(s):
        return {
            **s,
            "result": {
                "agent_name": "data_analysis",
                "status": "failed",
                "output": {},
                "references": [],
                "citations": [],
                "files": [],
                "token_usage": {},
                "error": "bad path",
                "lessons": [],
            },
        }

    monkeypatch.setattr("app.agents.analysis.data_analysis._read_dataset", _read_fail)

    out = await run(_base_state())
    result = out["result"]

    assert result is not None
    agent_result = AgentResult(**result)
    assert agent_result.agent_name == "data_analysis"
    assert agent_result.status == "failed"
    assert agent_result.error == "bad path"
    assert agent_result.files == []


def test_agent_result_contract_defaults():
    result = AgentResult(agent_name="data_analysis", status="success", output={})
    assert result.references == []
    assert result.citations == []
    assert result.files == []
    assert result.token_usage == {}
    assert result.error is None
    assert result.lessons == []


def test_agent_result_invalid_status():
    with pytest.raises(Exception):
        AgentResult(agent_name="data_analysis", status="invalid_status", output={})
