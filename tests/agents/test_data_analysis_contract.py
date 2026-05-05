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
                "section_findings": [
                    {
                        "section": "overview",
                        "finding": "rows look stable",
                        "confidence": "medium",
                        "interpretation": "Baseline structure is usable.",
                        "evidence_metrics": ["rows: 10"],
                        "observed": ["rows: 10"],
                        "limitations": [],
                        "next_checks": [],
                        "success": True,
                    }
                ],
                "analysis_limitations": ["Only a single preview slice was available."],
                "recommended_next_cuts": ["Slice by cohort."],
                "insight_report": {
                    "top_insights": [
                        {
                            "section": "overview",
                            "finding": "rows look stable",
                            "confidence": "medium",
                            "interpretation": "Baseline structure is usable.",
                        }
                    ],
                    "limitations": ["Only a single preview slice was available."],
                    "next_cuts": ["Slice by cohort."],
                },
                "evidence": [
                    {
                        "section": "overview",
                        "confidence": "medium",
                        "metrics": ["rows: 10"],
                        "observed": ["rows: 10"],
                    }
                ],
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
    assert "analysis_intent" in agent_result.output
    assert agent_result.output["analysis_intent"] == "deep_eda"
    assert agent_result.output["analysis_intent_reason"] == ""
    assert agent_result.output["analysis_results"] == [{"section": "overview", "success": True}]
    assert agent_result.output["section_findings"][0]["finding"] == "rows look stable"
    assert agent_result.output["insight_report"]["limitations"] == ["Only a single preview slice was available."]
    assert agent_result.output["evidence"][0]["metrics"] == ["rows: 10"]
    assert agent_result.output["analysis_limitations"] == ["Only a single preview slice was available."]
    assert agent_result.output["recommended_next_cuts"] == ["Slice by cohort."]
    assert agent_result.output["artifacts"] == [
        "notebook/eda.ipynb",
        "notebook/eda_sections.py",
        "deliverables/eda_report.md",
        "deliverables/stats.json",
    ]
    assert agent_result.files == [
        "notebook/eda.ipynb",
        "notebook/eda_sections.py",
        "deliverables/eda_report.md",
        "deliverables/stats.json",
    ]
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


@pytest.mark.asyncio
async def test_run_failure_preserves_explicit_dataset_source_error(monkeypatch):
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
                "error": "No CSV or XLSX dataset found. Upload one or more tabular files, or provide a valid dataset path.",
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
    assert agent_result.error == "No CSV or XLSX dataset found. Upload one or more tabular files, or provide a valid dataset path."
    assert agent_result.output == {}
    assert agent_result.files == []


def test_agent_result_contract_defaults():
    result = AgentResult(agent_name="data_analysis", status="success", output={})
    assert result.references == []
    assert result.citations == []
    assert result.files == []
    assert result.token_usage == {}
    assert result.error is None
    assert result.lessons == []




@pytest.mark.asyncio
async def test_run_success_populates_artifact_manifest(monkeypatch):
    async def _read(s):
        return {
            **s,
            "context_variables": {**s["context_variables"], "dataset_rel": "data.csv", "schema": {}},
        }

    async def _plan(s):
        return s

    async def _exec(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "section_outputs": [{"section": "overview", "success": True}],
                "section_findings": [
                    {
                        "section": "overview",
                        "finding": "rows look stable",
                        "confidence": "low",
                        "interpretation": "Evidence is thin.",
                        "evidence_metrics": ["rows: 10"],
                        "observed": ["rows: 10"],
                        "limitations": ["Only one sample window was inspected."],
                        "next_checks": ["Compare another segment."],
                        "success": True,
                    }
                ],
                "analysis_limitations": ["Only one sample window was inspected."],
                "recommended_next_cuts": ["Compare another segment."],
                "insight_report": {
                    "top_insights": [
                        {
                            "section": "overview",
                            "finding": "rows look stable",
                            "confidence": "low",
                            "interpretation": "Evidence is thin.",
                        }
                    ],
                    "limitations": ["Only one sample window was inspected."],
                    "next_cuts": ["Compare another segment."],
                },
                "evidence": [
                    {
                        "section": "overview",
                        "confidence": "low",
                        "metrics": ["rows: 10"],
                        "observed": ["rows: 10"],
                    }
                ],
            },
        }

    async def _format(s):
        return s

    async def _caption(s):
        return s

    async def _write(s):
        return {
            **s,
            "context_variables": {
                **s["context_variables"],
                "artifact_manifest": {
                    "run_id": "run_1",
                    "artifacts": [
                        {"type": "notebook", "path": "notebook/eda.ipynb", "status": "ready"},
                        {"type": "script", "path": "notebook/eda_sections.py", "status": "ready"},
                        {"type": "report", "path": "deliverables/eda_report.md", "status": "ready"},
                        {"type": "data", "path": "deliverables/stats.json", "status": "ready"},
                    ],
                    "warnings": [],
                    "stale": False,
                },
            },
        }

    monkeypatch.setattr("app.agents.analysis.data_analysis._read_dataset", _read)
    monkeypatch.setattr("app.agents.analysis.data_analysis._plan_analysis", _plan)
    monkeypatch.setattr("app.agents.analysis.data_analysis._execute_sections", _exec)
    monkeypatch.setattr("app.agents.analysis.data_analysis._format_apa_results", _format)
    monkeypatch.setattr("app.agents.analysis.data_analysis._generate_apa_figure_caption", _caption)
    monkeypatch.setattr("app.agents.analysis.data_analysis._write_report", _write)

    out = await run(_base_state())

    manifest = out["context_variables"].get("artifact_manifest")
    assert manifest is not None
    assert manifest["artifacts"][0]["path"] == "notebook/eda.ipynb"
    assert out["result"]["output"]["artifact_manifest"] == manifest
    assert out["result"]["output"]["analysis_results"] == [{"section": "overview", "success": True}]
    assert out["result"]["output"]["section_findings"][0]["confidence"] == "low"
    assert out["result"]["output"]["analysis_limitations"] == ["Only one sample window was inspected."]
    assert out["result"]["output"]["recommended_next_cuts"] == ["Compare another segment."]
