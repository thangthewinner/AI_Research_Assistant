from __future__ import annotations

import pytest

from app.agents.execution.auto_experiment import run


def _base_state() -> dict:
    return {
        "project_uuid": "p1",
        "workspace_path": "/tmp/ws/p1",
        "project_topic": "graph learning",
        "hardware_info": {},
        "task_input": "run experiments",
        "agent_name": "auto_experiment",
        "messages": [],
        "context_variables": {},
        "current_step": "",
        "step_outputs": {},
        "result": None,
        "retry_count": 0,
    }


@pytest.mark.asyncio
async def test_auto_experiment_success(monkeypatch):
    async def _setup(s):
        return s

    async def _plan(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "experiment_steps": [{"name": "s1"}],
            },
        }

    async def _exec(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "step_results": [{"step": "s1", "success": True}],
            },
        }

    async def _write(s):
        return s

    monkeypatch.setattr("app.agents.execution.auto_experiment._setup_env", _setup)
    monkeypatch.setattr("app.agents.execution.auto_experiment._plan_experiment", _plan)
    monkeypatch.setattr("app.agents.execution.auto_experiment._execute_all_steps", _exec)
    monkeypatch.setattr("app.agents.execution.auto_experiment._write_results", _write)

    out = await run(_base_state())
    assert out["result"]["status"] == "success"


@pytest.mark.asyncio
async def test_auto_experiment_partial(monkeypatch):
    async def _setup(s):
        return s

    async def _plan(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "experiment_steps": [{"name": "s1"}, {"name": "s2"}],
            },
        }

    async def _exec(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "step_results": [
                    {"step": "s1", "success": True},
                    {"step": "s2", "success": False},
                ],
            },
        }

    async def _write(s):
        return s

    monkeypatch.setattr("app.agents.execution.auto_experiment._setup_env", _setup)
    monkeypatch.setattr("app.agents.execution.auto_experiment._plan_experiment", _plan)
    monkeypatch.setattr("app.agents.execution.auto_experiment._execute_all_steps", _exec)
    monkeypatch.setattr("app.agents.execution.auto_experiment._write_results", _write)

    out = await run(_base_state())
    assert out["result"]["status"] == "partial"
