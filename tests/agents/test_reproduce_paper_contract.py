from __future__ import annotations

import pytest

from app.agents.execution.reproduce_paper import run


def _base_state() -> dict:
    return {
        "project_uuid": "p1",
        "workspace_path": "/tmp/ws/p1",
        "project_topic": "graph learning",
        "hardware_info": {},
        "task_input": "2301.00001",
        "agent_name": "reproduce_paper",
        "messages": [],
        "context_variables": {},
        "current_step": "",
        "step_outputs": {},
        "result": None,
        "retry_count": 0,
    }


@pytest.mark.asyncio
async def test_contract_agent_result_structure_success(monkeypatch):
    async def _parse(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "paper": {"title": "Test Paper"},
                "arxiv_id": "2301.00001",
            },
        }

    async def _noop(s):
        return s

    async def _impl(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "impl_code": "print('hello')",
                "impl_output": "hello\n",
                "impl_success": True,
            },
        }

    monkeypatch.setattr("app.agents.execution.reproduce_paper._parse_paper", _parse)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._index_paper", _noop)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._extract_algorithm", _noop)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._setup_env", _noop)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._implement_code", _impl)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._write_files", _noop)

    out = await run(_base_state())
    result = out["result"]

    assert result["agent_name"] == "reproduce_paper"
    assert result["status"] == "success"
    assert isinstance(result["output"], dict)
    assert "summary" in result["output"]
    assert "reproduced_results" in result["output"]
    assert "code_repo" in result["output"]
    assert "arxiv_id" in result["output"]
    assert "paper_title" in result["output"]
    assert isinstance(result["files"], list)
    assert len(result["files"]) == 2
    assert isinstance(result["references"], list)
    assert len(result["references"]) == 1
    assert result["references"][0]["arxiv_id"] == "2301.00001"
    assert isinstance(result.get("citations"), list)
    assert isinstance(result.get("token_usage"), dict)
    assert result.get("error") is None
    assert isinstance(result.get("lessons"), list)


@pytest.mark.asyncio
async def test_contract_agent_result_structure_partial(monkeypatch):
    async def _parse(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "paper": {"title": "Test Paper"},
                "arxiv_id": "2301.00001",
            },
        }

    async def _noop(s):
        return s

    async def _impl(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "impl_code": "print('hello')",
                "impl_output": "error: something broke",
                "impl_success": False,
            },
        }

    monkeypatch.setattr("app.agents.execution.reproduce_paper._parse_paper", _parse)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._index_paper", _noop)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._extract_algorithm", _noop)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._setup_env", _noop)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._implement_code", _impl)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._write_files", _noop)

    out = await run(_base_state())
    result = out["result"]

    assert result["agent_name"] == "reproduce_paper"
    assert result["status"] == "partial"
    assert isinstance(result["output"], dict)
    assert "summary" in result["output"]
    assert "impl_output" in result["output"]
    assert isinstance(result["error"], str)
    assert isinstance(result["files"], list)
    assert len(result["files"]) == 2
    assert isinstance(result["references"], list)
    assert len(result["references"]) == 1


@pytest.mark.asyncio
async def test_contract_agent_result_structure_failed(monkeypatch):
    async def _parse(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "paper": {"title": "Test Paper"},
                "arxiv_id": "2301.00001",
            },
        }

    async def _noop(s):
        return s

    async def _impl(s):
        raise RuntimeError("simulated crash")

    monkeypatch.setattr("app.agents.execution.reproduce_paper._parse_paper", _parse)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._index_paper", _noop)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._extract_algorithm", _noop)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._setup_env", _noop)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._implement_code", _impl)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._write_files", _noop)

    out = await run(_base_state())
    result = out["result"]

    assert result["agent_name"] == "reproduce_paper"
    assert result["status"] == "failed"
    assert isinstance(result["output"], dict)
    assert isinstance(result["error"], str)
    assert "simulated crash" in result["error"]
    assert isinstance(result.get("citations"), list)
    assert isinstance(result.get("lessons"), list)
