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


def _assert_agent_result_structure(result: dict):
    assert "agent_name" in result
    assert "status" in result
    assert "output" in result
    assert "references" in result
    assert "citations" in result
    assert "files" in result
    assert "token_usage" in result
    assert "error" in result
    assert "lessons" in result
    assert result["agent_name"] == "auto_experiment"


def _assert_output_keys(output: dict):
    assert "step_results" in output
    assert "success_count" in output
    assert "total_steps" in output
    assert "summary" in output


@pytest.mark.asyncio
async def test_contract_success_structure(monkeypatch):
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
    _assert_agent_result_structure(out["result"])
    assert out["result"]["status"] == "success"
    assert out["result"]["error"] is None
    assert out["result"]["files"] == ["notebook/results.json", "notebook/experiment_log.md"]
    _assert_output_keys(out["result"]["output"])
    assert out["result"]["output"]["success_count"] == 1
    assert out["result"]["output"]["total_steps"] == 1


@pytest.mark.asyncio
async def test_contract_partial_structure(monkeypatch):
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
    _assert_agent_result_structure(out["result"])
    assert out["result"]["status"] == "partial"
    assert out["result"]["error"] is not None
    assert out["result"]["files"] == ["notebook/results.json", "notebook/experiment_log.md"]
    _assert_output_keys(out["result"]["output"])
    assert out["result"]["output"]["success_count"] == 1
    assert out["result"]["output"]["total_steps"] == 2


@pytest.mark.asyncio
async def test_contract_failed_structure(monkeypatch):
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
                "step_results": [{"step": "s1", "success": False}],
            },
        }

    async def _write(s):
        return s

    monkeypatch.setattr("app.agents.execution.auto_experiment._setup_env", _setup)
    monkeypatch.setattr("app.agents.execution.auto_experiment._plan_experiment", _plan)
    monkeypatch.setattr("app.agents.execution.auto_experiment._execute_all_steps", _exec)
    monkeypatch.setattr("app.agents.execution.auto_experiment._write_results", _write)

    out = await run(_base_state())
    _assert_agent_result_structure(out["result"])
    assert out["result"]["status"] == "failed"
    assert out["result"]["error"] is not None
    _assert_output_keys(out["result"]["output"])
    assert out["result"]["output"]["success_count"] == 0
    assert out["result"]["output"]["total_steps"] == 1


@pytest.mark.asyncio
async def test_contract_no_steps_structure(monkeypatch):
    async def _setup(s):
        return s

    async def _plan(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "experiment_steps": [],
            },
        }

    async def _exec(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "step_results": [],
            },
        }

    async def _write(s):
        return s

    monkeypatch.setattr("app.agents.execution.auto_experiment._setup_env", _setup)
    monkeypatch.setattr("app.agents.execution.auto_experiment._plan_experiment", _plan)
    monkeypatch.setattr("app.agents.execution.auto_experiment._execute_all_steps", _exec)
    monkeypatch.setattr("app.agents.execution.auto_experiment._write_results", _write)

    out = await run(_base_state())
    _assert_agent_result_structure(out["result"])
    assert out["result"]["status"] == "failed"
    assert out["result"]["output"].get("summary") == "No experiment steps were planned or executed."


@pytest.mark.asyncio
async def test_contract_crash_structure(monkeypatch):
    async def _setup(s):
        raise RuntimeError("test crash")

    monkeypatch.setattr("app.agents.execution.auto_experiment._setup_env", _setup)

    out = await run(_base_state())
    _assert_agent_result_structure(out["result"])
    assert out["result"]["status"] == "failed"
    assert "test crash" in out["result"]["error"]
