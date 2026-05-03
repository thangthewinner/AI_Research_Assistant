from __future__ import annotations

import pytest

from app.agents.writing.paper_writing import run


def _base_state(**overrides) -> dict:
    state = {
        "project_uuid": "p1",
        "workspace_path": "/tmp/ws/p1",
        "project_topic": "graph learning",
        "hardware_info": {},
        "task_input": "write paper",
        "agent_name": "paper_writing",
        "messages": [],
        "context_variables": {},
        "current_step": "",
        "step_outputs": {},
        "result": None,
        "retry_count": 0,
    }
    state.update(overrides)
    return state


async def _mock_state(*args, **kw):
    return args[0]


async def _compile_success(state):
    return {
        **state,
        "context_variables": {
            **state.get("context_variables", {}),
            "pdf_success": True,
            "compile_log": "",
        },
    }


async def _compile_fail(state):
    return {
        **state,
        "context_variables": {
            **state.get("context_variables", {}),
            "pdf_success": False,
            "compile_log": "error: pdflatex not found",
        },
    }


async def _mock_load_inputs(state):
    return {
        **state,
        "context_variables": {
            "method_design": "",
            "survey_summary": "",
            "results": {},
            "papers": [],
            "figures_list": [],
        },
    }


@pytest.mark.asyncio
async def test_contract_success(monkeypatch):
    monkeypatch.setattr(
        "app.agents.writing.paper_writing._load_inputs", _mock_load_inputs
    )
    monkeypatch.setattr(
        "app.agents.writing.paper_writing._write_section_node", _mock_state
    )
    monkeypatch.setattr(
        "app.agents.writing.paper_writing.query_paper_memory",
        lambda *a, **kw: "",
    )
    monkeypatch.setattr(
        "app.agents.writing.paper_writing._build_paper_summary", lambda s: "summary"
    )
    monkeypatch.setattr(
        "app.agents.writing.paper_writing._assemble_latex", _mock_state
    )
    monkeypatch.setattr(
        "app.agents.writing.paper_writing._compile_pdf", _compile_success
    )
    monkeypatch.setattr(
        "app.agents.writing.paper_writing.format_refs", lambda r: ""
    )
    monkeypatch.setattr(
        "app.agents.writing.paper_writing.extract_key_results", lambda r: ""
    )

    out = await run(_base_state())
    result = out["result"]
    assert result["agent_name"] == "paper_writing"
    assert result["status"] == "success"
    assert "Paper Generated" in result["output"]["summary"]
    assert "PDF compiled" in result["output"]["summary"]
    assert "latex_sections" in result["output"]
    assert "pdf_path" in result["output"]
    assert isinstance(result["files"], list)
    assert result["error"] is None
    assert isinstance(result.get("token_usage"), dict)


@pytest.mark.asyncio
async def test_contract_partial(monkeypatch):
    monkeypatch.setattr(
        "app.agents.writing.paper_writing._load_inputs", _mock_load_inputs
    )
    monkeypatch.setattr(
        "app.agents.writing.paper_writing._write_section_node", _mock_state
    )
    monkeypatch.setattr(
        "app.agents.writing.paper_writing.query_paper_memory",
        lambda *a, **kw: "",
    )
    monkeypatch.setattr(
        "app.agents.writing.paper_writing._build_paper_summary", lambda s: "summary"
    )
    monkeypatch.setattr(
        "app.agents.writing.paper_writing._assemble_latex", _mock_state
    )
    monkeypatch.setattr(
        "app.agents.writing.paper_writing._compile_pdf", _compile_fail
    )
    monkeypatch.setattr(
        "app.agents.writing.paper_writing.format_refs", lambda r: ""
    )
    monkeypatch.setattr(
        "app.agents.writing.paper_writing.extract_key_results", lambda r: ""
    )

    out = await run(_base_state())
    result = out["result"]
    assert result["agent_name"] == "paper_writing"
    assert result["status"] == "partial"
    assert "summary" in result["output"]
    assert result["error"] is not None
    assert "compile_log" not in str(result["error"]).lower()


@pytest.mark.asyncio
async def test_contract_failed(monkeypatch):
    async def _fail(state):
        msg = "something went wrong"
        raise RuntimeError(msg)

    monkeypatch.setattr("app.agents.writing.paper_writing._load_inputs", _fail)

    out = await run(_base_state())
    result = out["result"]
    assert result["agent_name"] == "paper_writing"
    assert result["status"] == "failed"
    assert result["error"] is not None
    assert result["output"] == {}
    assert result["files"] == []
