from __future__ import annotations

import pytest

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
async def test_data_analysis_success(monkeypatch):
    async def _read(s):
        return {
            **s,
            "context_variables": {**s["context_variables"], "dataset_rel": "data.csv"},
        }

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
    assert out["result"]["status"] == "success"


@pytest.mark.asyncio
async def test_data_analysis_early_fail_returns_state(monkeypatch):
    async def _read_fail(s):
        return {
            **s,
            "result": {
                "status": "failed",
                "output": {},
                "files": [],
                "error": "bad path",
            },
        }

    monkeypatch.setattr("app.agents.analysis.data_analysis._read_dataset", _read_fail)
    out = await run(_base_state())
    assert out["result"]["status"] == "failed"
