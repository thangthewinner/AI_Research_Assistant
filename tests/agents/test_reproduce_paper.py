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
async def test_reproduce_paper_success(monkeypatch):
    async def _parse(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "paper": {"title": "P"},
                "arxiv_id": "2301.00001",
            },
        }

    async def _index(s):
        return s

    async def _extract(s):
        return {
            **s,
            "context_variables": {**s["context_variables"], "algorithm": "algo"},
        }

    async def _setup(s):
        return s

    async def _impl(s):
        return {
            **s,
            "context_variables": {**s["context_variables"], "impl_success": True},
        }

    async def _write(s):
        return s

    monkeypatch.setattr("app.agents.execution.reproduce_paper._parse_paper", _parse)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._index_paper", _index)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._extract_algorithm", _extract)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._setup_env", _setup)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._implement_code", _impl)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._write_files", _write)

    out = await run(_base_state())
    assert out["result"]["status"] == "success"


@pytest.mark.asyncio
async def test_reproduce_paper_partial(monkeypatch):
    async def _parse(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "paper": {"title": "P"},
                "arxiv_id": "2301.00001",
            },
        }

    async def _index(s):
        return s

    async def _extract(s):
        return {
            **s,
            "context_variables": {**s["context_variables"], "algorithm": "algo"},
        }

    async def _setup(s):
        return s

    async def _impl(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "impl_success": False,
                "impl_output": "err",
            },
        }

    async def _write(s):
        return s

    monkeypatch.setattr("app.agents.execution.reproduce_paper._parse_paper", _parse)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._index_paper", _index)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._extract_algorithm", _extract)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._setup_env", _setup)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._implement_code", _impl)
    monkeypatch.setattr("app.agents.execution.reproduce_paper._write_files", _write)

    out = await run(_base_state())
    assert out["result"]["status"] == "partial"
