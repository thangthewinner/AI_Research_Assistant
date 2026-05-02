from __future__ import annotations

import pytest

from app.agents.design.method_design import run


def _base_state() -> dict:
    return {
        "project_uuid": "p1",
        "workspace_path": "/tmp/ws/p1",
        "project_topic": "graph learning",
        "hardware_info": {},
        "task_input": "design method",
        "agent_name": "method_design",
        "messages": [],
        "context_variables": {"architecture": "test arch", "algorithm": "test algo"},
        "current_step": "",
        "step_outputs": {},
        "result": None,
        "retry_count": 0,
    }


@pytest.mark.asyncio
async def test_method_design_contract_success_structure(monkeypatch):
    async def _pass(s):
        return s

    monkeypatch.setattr("app.agents.design.method_design._load_context", _pass)
    monkeypatch.setattr("app.agents.design.method_design._design_architecture", _pass)
    monkeypatch.setattr("app.agents.design.method_design._design_algorithm", _pass)
    monkeypatch.setattr("app.agents.design.method_design._assess_evidence_quality", _pass)
    monkeypatch.setattr("app.agents.design.method_design._generate_method_tradeoffs", _pass)
    monkeypatch.setattr("app.agents.design.method_design._write_files", _pass)

    out = await run(_base_state())
    result = out["result"]

    assert result is not None
    assert result["agent_name"] == "method_design"
    assert result["status"] == "success"
    assert "architecture" in result["output"]
    assert "algorithm" in result["output"]
    assert "evidence_quality" in result["output"]
    assert "method_tradeoffs" in result["output"]
    assert "summary" in result["output"]
    assert result["error"] is None
    assert isinstance(result["files"], list)
    assert isinstance(result["references"], list)
    assert isinstance(result["citations"], list)
    assert isinstance(result["token_usage"], dict)
    assert isinstance(result["lessons"], list)


@pytest.mark.asyncio
async def test_method_design_contract_failure_structure(monkeypatch):
    async def _fail(s):
        raise ValueError("test failure")

    monkeypatch.setattr("app.agents.design.method_design._load_context", _fail)

    out = await run(_base_state())
    result = out["result"]

    assert result is not None
    assert result["agent_name"] == "method_design"
    assert result["status"] == "failed"
    assert "test failure" in result["error"]
    assert isinstance(result["files"], list)
    assert isinstance(result["references"], list)
    assert isinstance(result["citations"], list)
    assert isinstance(result["token_usage"], dict)
    assert isinstance(result["lessons"], list)


@pytest.mark.asyncio
async def test_method_design_contract_output_keys(monkeypatch):
    async def _pass(s):
        return s

    monkeypatch.setattr("app.agents.design.method_design._load_context", _pass)
    monkeypatch.setattr("app.agents.design.method_design._design_architecture", _pass)
    monkeypatch.setattr("app.agents.design.method_design._design_algorithm", _pass)
    monkeypatch.setattr("app.agents.design.method_design._assess_evidence_quality", _pass)
    monkeypatch.setattr("app.agents.design.method_design._generate_method_tradeoffs", _pass)
    monkeypatch.setattr("app.agents.design.method_design._write_files", _pass)

    out = await run(_base_state())
    output = out["result"]["output"]

    expected_keys = {"summary", "architecture", "algorithm", "evidence_quality", "method_tradeoffs"}
    assert output.keys() == expected_keys
