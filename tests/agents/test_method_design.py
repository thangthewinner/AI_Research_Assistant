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
        "context_variables": {},
        "current_step": "",
        "step_outputs": {},
        "result": None,
        "retry_count": 0,
    }


@pytest.mark.asyncio
async def test_method_design_success_flow(monkeypatch):
    async def _load(s):
        return {**s, "context_variables": {**s["context_variables"], "papers": []}}

    async def _arch(s):
        return {
            **s,
            "context_variables": {**s["context_variables"], "architecture": "arch"},
        }

    async def _algo(s):
        return {
            **s,
            "context_variables": {**s["context_variables"], "algorithm": "algo"},
        }

    async def _write(s):
        return s

    async def _quality(s):
        return {**s, "context_variables": {**s["context_variables"], "evidence_quality": "GRADE High"}}

    async def _tradeoffs(s):
        return {**s, "context_variables": {**s["context_variables"], "method_tradeoffs": "tradeoffs"}}

    monkeypatch.setattr("app.agents.design.method_design._load_context", _load)
    monkeypatch.setattr("app.agents.design.method_design._design_architecture", _arch)
    monkeypatch.setattr("app.agents.design.method_design._design_algorithm", _algo)
    monkeypatch.setattr("app.agents.design.method_design._assess_evidence_quality", _quality)
    monkeypatch.setattr("app.agents.design.method_design._generate_method_tradeoffs", _tradeoffs)
    monkeypatch.setattr("app.agents.design.method_design._write_files", _write)

    out = await run(_base_state())
    assert out["result"]["status"] == "success"
    assert "Method Design" in out["result"]["output"]["summary"]
