from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.agents.analysis.data_analysis import (
    _execute_sections,
    _build_success_summary,
    _extract_evidence_metrics,
    _extract_section_finding,
    _rank_section_findings,
    _read_dataset,
    _write_report,
    run,
)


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



def test_build_success_summary_uses_vietnamese_labels():
    summary = _build_success_summary(
        "data.csv",
        [{"section": "distributions", "success": True}],
        {"artifacts": [{"path": "deliverables/eda_report.md", "status": "ready"}]},
        "deep_eda",
        [
            {
                "section": "distributions",
                "finding": "doanh thu nhóm A cao hơn nhóm B",
                "confidence": "high",
                "interpretation": "Chênh lệch đủ lớn để ưu tiên kiểm tra theo nhóm.",
            }
        ],
        ["Chỉ có một lát cắt dữ liệu."],
        ["So sánh thêm theo thời gian."],
        "vi",
    )

    assert "Đã phân tích xong data.csv." in summary
    assert "Insight có bằng chứng mạnh nhất:" in summary
    assert "Diễn giải:" in summary
    assert "Giới hạn quan trọng:" in summary
    assert "Hướng phân tích tiếp theo:" in summary
    assert "Top grounded insights:" not in summary


@pytest.mark.asyncio
async def test_execute_sections_falls_back_when_shape_dtypes_code_fails_validation(monkeypatch):
    async def _fake_llm_call(_model, _system, _user, state=None):
        return "SHAPE_DTYPES_SUMMARY: invalid"

    class _ValidationResult:
        def __init__(self, valid):
            self.valid = valid
            self.errors = ["SyntaxError: invalid syntax at line 54, column 28"] if not valid else []

    async def _fake_uv_run(code, _workspace_path, timeout=120, sandbox=True):
        assert code.startswith("\nimport pandas as pd")
        yield "File: data.csv\n"
        yield "Rows: 10\n"
        yield "Columns: 3\n"
        yield "Dtypes: user_id=int64, spend=float64, segment=object\n\n"
        yield "SHAPE_DTYPES_SUMMARY: Rows: 10; Columns: 3 in data.csv\n"

    def _validate(code):
        return _ValidationResult(valid="SHAPE_DTYPES_SUMMARY:" not in code)

    monkeypatch.setattr("app.agents.analysis.data_analysis.llm_call", _fake_llm_call)
    monkeypatch.setattr("app.tools.validation.code_validator.validate_code", _validate)
    monkeypatch.setattr("app.tools.execution.uv_executor.uv_run", _fake_uv_run)
    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"llm_model_fast": "fast"})())

    state = {
        **_base_state(),
        "context_variables": {
            "sections": ["shape/dtypes"],
            "dataset_path_prompt": "data.csv",
            "dataset_rel": "data.csv",
            "dataset_sources": [
                {
                    "name": "data.csv",
                    "relative_path": "data.csv",
                    "absolute_path": "/tmp/ws/p1/data.csv",
                }
            ],
            "schema": {"columns": ["user_id", "spend", "segment"]},
        },
    }

    out = await _execute_sections(state)

    item = out["context_variables"]["section_outputs"][0]
    assert item["success"] is True
    assert "SHAPE_DTYPES_SUMMARY:" in item["output"]
    assert "invalid syntax at line 54, column 28" not in item["output"]


def test_rank_section_findings_penalizes_identifier_headlines_when_better_metric_exists():
    ranked = _rank_section_findings(
        [
            {
                "section": "distributions",
                "success": True,
                "output": "DISTRIBUTIONS_SUMMARY: Distribution for user_id: mean=502.00, median=501.00, min=1.00, max=999.00 in data.csv\nOBSERVED: user IDs span 1 to 999\n",
                "code": "",
            },
            {
                "section": "outliers",
                "success": True,
                "output": "OUTLIERS_SUMMARY: spend outliers=7 in data.csv\nOBSERVED: spend outliers include 900.0, 1100.0\n",
                "code": "",
            },
        ]
    )

    assert ranked[0]["section"] == "outliers"
    assert "spend" in ranked[0]["finding"]


def test_rank_section_findings_demotes_shape_dtypes_when_stronger_sections_exist():
    ranked = _rank_section_findings(
        [
            {
                "section": "shape/dtypes",
                "success": True,
                "output": "SHAPE_DTYPES_SUMMARY: Rows: 1000; Columns: 12 in data.csv\nOBSERVED: dataset has 1000 rows\n",
                "code": "",
            },
            {
                "section": "missing values",
                "success": True,
                "output": "MISSING_VALUES_SUMMARY: missing values in churn_score=42 in data.csv\nOBSERVED: churn_score missingness clusters in one segment\n",
                "code": "",
            },
            {
                "section": "correlations",
                "success": True,
                "output": "CORRELATIONS_SUMMARY: strongest pair spend vs orders = 0.81 in data.csv\nOBSERVED: spend rises with order count\n",
                "code": "",
            },
        ]
    )

    assert [item["section"] for item in ranked[:2]] == ["missing values", "correlations"]
    assert ranked[-1]["section"] == "shape/dtypes"


def test_extract_evidence_metrics_filters_generic_lines():
    metrics = _extract_evidence_metrics(
        "Correlation summary:\n"
        "Not enough numeric columns for correlation analysis.\n"
        "CORRELATIONS_SUMMARY: strongest pair spend vs orders = 0.81 in data.csv\n"
        "Correlation between spend and orders = 0.81\n"
    )

    assert metrics == [
        "CORRELATIONS_SUMMARY: strongest pair spend vs orders = 0.81 in data.csv",
        "Correlation between spend and orders = 0.81",
    ]


def test_extract_evidence_metrics_drops_zero_signal_outlier_lines():
    metrics = _extract_evidence_metrics(
        "Outlier column: user_id\n"
        "Outlier count: 0\n"
        "OUTLIERS_SUMMARY: price outliers=0 in data.csv\n"
        "Correlation between spend and orders = 0.81\n"
    )

    assert metrics == ["Correlation between spend and orders = 0.81"]


@pytest.mark.asyncio
async def test_execute_sections_falls_back_for_distributions_column_mismatch(monkeypatch):
    async def _fake_llm_call(_model, _system, _user, state=None):
        return "print(implicit_ratings_df['rating'].value_counts())"

    class _ValidationResult:
        def __init__(self):
            self.valid = True
            self.errors = []

    async def _fake_uv_run(code, _workspace_path, timeout=120, sandbox=True):
        if "implicit_ratings_df['rating']" in code:
            yield "Traceback (most recent call last):\n"
            yield "KeyError: 'rating'\n"
            return
        yield "File: user_data/implicit_ratings_en.csv\n"
        yield "Rows: 4, Columns: 3\n"
        yield "Distribution for views: mean=4.50, median=4.00, min=1.00, max=9.00\n"
        yield "DISTRIBUTIONS_SUMMARY: Distribution for views: mean=4.50, median=4.00, min=1.00, max=9.00 in user_data/implicit_ratings_en.csv\n"

    monkeypatch.setattr("app.agents.analysis.data_analysis.llm_call", _fake_llm_call)
    monkeypatch.setattr("app.tools.validation.code_validator.validate_code", lambda _code: _ValidationResult())
    monkeypatch.setattr("app.tools.execution.uv_executor.uv_run", _fake_uv_run)
    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"llm_model_fast": "fast"})())

    state = {
        **_base_state(),
        "context_variables": {
            "sections": ["distributions"],
            "dataset_path_prompt": '["user_data/implicit_ratings_en.csv"]',
            "dataset_rel": "user_data/implicit_ratings_en.csv",
            "dataset_sources": [
                {
                    "name": "implicit_ratings_en.csv",
                    "relative_path": "user_data/implicit_ratings_en.csv",
                    "absolute_path": "/tmp/ws/p1/user_data/implicit_ratings_en.csv",
                }
            ],
            "schema": {"columns": ["user_id", "item_id", "views"]},
        },
    }

    out = await _execute_sections(state)

    outputs = out["context_variables"]["section_outputs"]
    assert outputs[0]["section"] == "distributions"
    assert outputs[0]["success"] is True
    assert "Distribution for views" in outputs[0]["output"]
    assert "DISTRIBUTIONS_SUMMARY:" in outputs[0]["output"]
    assert "implicit_ratings_df['rating']" not in outputs[0]["code"]

    section_findings = out["context_variables"]["section_findings"]
    assert section_findings[0]["section"] == "distributions"
    assert "views" in section_findings[0]["finding"]
    assert out["context_variables"]["analysis_results"] == outputs


def test_extract_section_finding_prefers_canonical_summary_line():
    output = "rows=10\nDISTRIBUTIONS_SUMMARY: views mean=4.50 median=4.00 min=1.00 max=9.00\n"

    finding = _extract_section_finding("distributions", output)

    assert finding == "views mean=4.50 median=4.00 min=1.00 max=9.00"


@pytest.mark.asyncio
async def test_execute_sections_appends_summary_line_when_model_omits_it(monkeypatch):
    async def _fake_llm_call(_model, _system, _user, state=None):
        return "print('Rows: 10\\nColumns: 3')"

    class _ValidationResult:
        def __init__(self):
            self.valid = True
            self.errors = []

    async def _fake_uv_run(_code, _workspace_path, timeout=120, sandbox=True):
        yield "Rows: 10\nColumns: 3\n"

    monkeypatch.setattr("app.agents.analysis.data_analysis.llm_call", _fake_llm_call)
    monkeypatch.setattr("app.tools.validation.code_validator.validate_code", lambda _code: _ValidationResult())
    monkeypatch.setattr("app.tools.execution.uv_executor.uv_run", _fake_uv_run)
    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"llm_model_fast": "fast"})())

    state = {
        **_base_state(),
        "context_variables": {
            "sections": ["shape/dtypes"],
            "dataset_path_prompt": "data.csv",
            "dataset_rel": "data.csv",
            "schema": {"columns": ["a", "b", "c"]},
        },
    }

    out = await _execute_sections(state)

    output = out["context_variables"]["section_outputs"][0]["output"]
    assert "Rows: 10" in output
    assert "SHAPE_DTYPES_SUMMARY: Rows: 10" in output


def test_extract_section_finding_uses_section_specific_preferences():
    shape_output = """Users DataFrame dtypes:
user_id    int64
Users DataFrame shape: (3, 2)
"""
    missing_output = """Missing values in users_en.csv:
Series([], dtype: int64)
Total missing values in all datasets:
{'users': 0, 'items': 0}
"""

    shape_finding = _extract_section_finding("shape/dtypes", shape_output)
    missing_finding = _extract_section_finding("missing values", missing_output)

    assert shape_finding == "Users DataFrame shape: (3, 2)"
    assert missing_finding == "{'users': 0, 'items': 0}"


@pytest.mark.asyncio
async def test_execute_sections_falls_back_when_distributions_code_fails_validation(monkeypatch):
    async def _fake_llm_call(_model, _system, _user, state=None):
        return "DISTRIBUTIONS_SUMMARY: invalid"

    class _ValidationResult:
        def __init__(self, valid):
            self.valid = valid
            self.errors = ["SyntaxError: invalid syntax"] if not valid else []

    async def _fake_uv_run(code, _workspace_path, timeout=120, sandbox=True):
        assert code.startswith("\nimport pandas as pd")
        yield "File: user_data/implicit_ratings_en.csv\n"
        yield "Rows: 4, Columns: 3\n"
        yield "Distribution for views: mean=4.50, median=4.00, min=1.00, max=9.00\n"
        yield "DISTRIBUTIONS_SUMMARY: Distribution for views: mean=4.50, median=4.00, min=1.00, max=9.00 in user_data/implicit_ratings_en.csv\n"

    def _validate(code):
        return _ValidationResult(valid="DISTRIBUTIONS_SUMMARY:" not in code)

    monkeypatch.setattr("app.agents.analysis.data_analysis.llm_call", _fake_llm_call)
    monkeypatch.setattr("app.tools.validation.code_validator.validate_code", _validate)
    monkeypatch.setattr("app.tools.execution.uv_executor.uv_run", _fake_uv_run)
    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"llm_model_fast": "fast"})())

    state = {
        **_base_state(),
        "context_variables": {
            "sections": ["distributions"],
            "dataset_path_prompt": '["user_data/implicit_ratings_en.csv"]',
            "dataset_rel": "user_data/implicit_ratings_en.csv",
            "dataset_sources": [
                {
                    "name": "implicit_ratings_en.csv",
                    "relative_path": "user_data/implicit_ratings_en.csv",
                    "absolute_path": "/tmp/ws/p1/user_data/implicit_ratings_en.csv",
                }
            ],
            "schema": {"columns": ["user_id", "item_id", "views"]},
        },
    }

    out = await _execute_sections(state)

    item = out["context_variables"]["section_outputs"][0]
    assert item["success"] is True
    assert "DISTRIBUTIONS_SUMMARY:" in item["output"]
    assert "invalid syntax" not in item["output"]


@pytest.mark.asyncio
async def test_execute_sections_falls_back_when_missing_values_code_fails_validation(monkeypatch):
    async def _fake_llm_call(_model, _system, _user, state=None):
        return "MISSING_VALUES_SUMMARY: invalid"

    class _ValidationResult:
        def __init__(self, valid):
            self.valid = valid
            self.errors = ["SyntaxError: invalid syntax"] if not valid else []

    async def _fake_uv_run(code, _workspace_path, timeout=120, sandbox=True):
        assert code.startswith("\nimport pandas as pd")
        yield "File: user_data/users_en.csv\n"
        yield "Total missing values: 0\n"
        yield "Missing by column: none\n\n"
        yield "MISSING_VALUES_SUMMARY: user_data/users_en.csv=0\n"

    def _validate(code):
        return _ValidationResult(valid="MISSING_VALUES_SUMMARY:" not in code)

    monkeypatch.setattr("app.agents.analysis.data_analysis.llm_call", _fake_llm_call)
    monkeypatch.setattr("app.tools.validation.code_validator.validate_code", _validate)
    monkeypatch.setattr("app.tools.execution.uv_executor.uv_run", _fake_uv_run)
    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"llm_model_fast": "fast"})())

    state = {
        **_base_state(),
        "context_variables": {
            "sections": ["missing values"],
            "dataset_path_prompt": '["user_data/users_en.csv"]',
            "dataset_rel": "user_data/users_en.csv",
            "dataset_sources": [
                {
                    "name": "users_en.csv",
                    "relative_path": "user_data/users_en.csv",
                    "absolute_path": "/tmp/ws/p1/user_data/users_en.csv",
                }
            ],
            "schema": {"columns": ["user_id", "segment"]},
        },
    }

    out = await _execute_sections(state)

    item = out["context_variables"]["section_outputs"][0]
    assert item["success"] is True
    assert "MISSING_VALUES_SUMMARY:" in item["output"]
    assert "invalid syntax" not in item["output"]


@pytest.mark.asyncio
async def test_execute_sections_falls_back_when_outliers_code_fails_validation(monkeypatch):
    async def _fake_llm_call(_model, _system, _user, state=None):
        return "OUTLIERS_SUMMARY: invalid"

    class _ValidationResult:
        def __init__(self, valid):
            self.valid = valid
            self.errors = ["SyntaxError: invalid syntax"] if not valid else []

    async def _fake_uv_run(code, _workspace_path, timeout=120, sandbox=True):
        assert code.startswith("\nimport pandas as pd")
        yield "File: user_data/items_en.csv\n"
        yield "Outlier column: price\n"
        yield "Outlier count: 0\n\n"
        yield "OUTLIERS_SUMMARY: price outliers=0 in user_data/items_en.csv\n"

    def _validate(code):
        return _ValidationResult(valid="OUTLIERS_SUMMARY:" not in code)

    monkeypatch.setattr("app.agents.analysis.data_analysis.llm_call", _fake_llm_call)
    monkeypatch.setattr("app.tools.validation.code_validator.validate_code", _validate)
    monkeypatch.setattr("app.tools.execution.uv_executor.uv_run", _fake_uv_run)
    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"llm_model_fast": "fast"})())

    state = {
        **_base_state(),
        "context_variables": {
            "sections": ["outliers"],
            "dataset_path_prompt": '["user_data/items_en.csv"]',
            "dataset_rel": "user_data/items_en.csv",
            "dataset_sources": [
                {
                    "name": "items_en.csv",
                    "relative_path": "user_data/items_en.csv",
                    "absolute_path": "/tmp/ws/p1/user_data/items_en.csv",
                }
            ],
            "schema": {"columns": ["item_id", "category", "price"]},
        },
    }

    out = await _execute_sections(state)

    item = out["context_variables"]["section_outputs"][0]
    assert item["success"] is True
    assert "OUTLIERS_SUMMARY:" in item["output"]
    assert "invalid syntax" not in item["output"]


@pytest.mark.asyncio
async def test_execute_sections_falls_back_when_correlations_code_fails_validation(monkeypatch):
    async def _fake_llm_call(_model, _system, _user, state=None):
        return "CORRELATIONS_SUMMARY: invalid"

    class _ValidationResult:
        def __init__(self, valid):
            self.valid = valid
            self.errors = ["SyntaxError: invalid decimal literal"] if not valid else []

    async def _fake_uv_run(code, _workspace_path, timeout=120, sandbox=True):
        assert code.startswith("\nimport json")
        yield "Correlation summary:\n"
        yield "- user_data/items_en.csv numeric columns: item_id, price\n"
        yield "  strongest pair item_id vs price = 0.866\n"
        yield "Common columns across files: item_id\n"
        yield "CORRELATIONS_SUMMARY: strongest pair item_id vs price = 0.866 in user_data/items_en.csv\n"

    def _validate(code):
        return _ValidationResult(valid="CORRELATIONS_SUMMARY:" not in code)

    monkeypatch.setattr("app.agents.analysis.data_analysis.llm_call", _fake_llm_call)
    monkeypatch.setattr("app.tools.validation.code_validator.validate_code", _validate)
    monkeypatch.setattr("app.tools.execution.uv_executor.uv_run", _fake_uv_run)
    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"llm_model_fast": "fast"})())

    state = {
        **_base_state(),
        "context_variables": {
            "sections": ["correlations"],
            "dataset_path_prompt": '["user_data/items_en.csv"]',
            "dataset_rel": "user_data/items_en.csv",
            "dataset_sources": [
                {
                    "name": "items_en.csv",
                    "relative_path": "user_data/items_en.csv",
                    "absolute_path": "/tmp/ws/p1/user_data/items_en.csv",
                }
            ],
            "schema": {"columns": ["item_id", "category", "price"]},
        },
    }

    out = await _execute_sections(state)

    item = out["context_variables"]["section_outputs"][0]
    assert item["success"] is True
    assert "CORRELATIONS_SUMMARY:" in item["output"]
    assert "invalid decimal literal" not in item["output"]


@pytest.mark.asyncio
async def test_execute_sections_falls_back_for_time_series_column_mismatch(monkeypatch):
    async def _fake_llm_call(_model, _system, _user, state=None):
        return "print(implicit_ratings['timestamp'].head())"

    class _ValidationResult:
        def __init__(self):
            self.valid = True
            self.errors = []

    async def _fake_uv_run(code, _workspace_path, timeout=120, sandbox=True):
        if "implicit_ratings['timestamp']" in code:
            yield "Traceback (most recent call last):\n"
            yield "KeyError: 'timestamp'\n"
            return
        yield "File: user_data/explicit_ratings_en.csv\n"
        yield "Time column: timestamp\n"
        yield "Date range: 2026-01-01 to 2026-01-03\n"
        yield "Observations with valid timestamps: 3\n"
        yield "Unique days: 3\n"
        yield "Peak daily count: 1\n"
        yield "Average daily count: 1.00\n"
        yield "TIME_SERIES_SUMMARY: date range 2026-01-01 to 2026-01-03; unique days=3; avg daily=1.00 in user_data/explicit_ratings_en.csv\n"

    monkeypatch.setattr("app.agents.analysis.data_analysis.llm_call", _fake_llm_call)
    monkeypatch.setattr("app.tools.validation.code_validator.validate_code", lambda _code: _ValidationResult())
    monkeypatch.setattr("app.tools.execution.uv_executor.uv_run", _fake_uv_run)
    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"llm_model_fast": "fast"})())

    state = {
        **_base_state(),
        "context_variables": {
            "sections": ["time series"],
            "dataset_path_prompt": '["user_data/implicit_ratings_en.csv", "user_data/explicit_ratings_en.csv"]',
            "dataset_rel": "user_data/implicit_ratings_en.csv, user_data/explicit_ratings_en.csv",
            "dataset_sources": [
                {
                    "name": "implicit_ratings_en.csv",
                    "relative_path": "user_data/implicit_ratings_en.csv",
                    "absolute_path": "/tmp/ws/p1/user_data/implicit_ratings_en.csv",
                },
                {
                    "name": "explicit_ratings_en.csv",
                    "relative_path": "user_data/explicit_ratings_en.csv",
                    "absolute_path": "/tmp/ws/p1/user_data/explicit_ratings_en.csv",
                },
            ],
            "schema": {"columns": ["user_id", "item_id", "timestamp"]},
        },
    }

    out = await _execute_sections(state)

    outputs = out["context_variables"]["section_outputs"]
    assert outputs[0]["section"] == "time series"
    assert outputs[0]["success"] is True
    assert "Time column: timestamp" in outputs[0]["output"]
    assert "TIME_SERIES_SUMMARY:" in outputs[0]["output"]
    assert "implicit_ratings['timestamp']" not in outputs[0]["code"]


@pytest.mark.asyncio
async def test_read_dataset_rejects_pdf_only_attachment_bundle(tmp_path, monkeypatch):
    workspace_root = tmp_path / "workspaces"
    project_root = workspace_root / "p1"
    user_data = project_root / "user_data"
    user_data.mkdir(parents=True)
    (user_data / "paper.pdf").write_bytes(b"%PDF-1.4\nmock")

    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"workspace_root": str(workspace_root)})())

    state = {
        **_base_state(),
        "workspace_path": str(project_root),
        "task_input": "analyze this pdf",
        "context_variables": {
            "chat_attachments": [
                {"name": "paper.pdf", "path": "user_data/paper.pdf", "preview_kind": "pdf", "size": len(b"%PDF-1.4\nmock")},
            ]
        },
    }

    out = await _read_dataset(state)

    assert out["result"] is not None
    assert out["result"]["status"] == "failed"
    assert out["result"]["error"] == "No CSV or XLSX dataset found. Upload one or more tabular files, or provide a valid dataset path."


@pytest.mark.asyncio
async def test_read_dataset_rejects_historical_pdf_only_attachment_bundle(tmp_path, monkeypatch):
    workspace_root = tmp_path / "workspaces"
    project_root = workspace_root / "p1"
    user_data = project_root / "user_data"
    user_data.mkdir(parents=True)
    (user_data / "paper.pdf").write_bytes(b"%PDF-1.4\nmock")

    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"workspace_root": str(workspace_root)})())

    state = {
        **_base_state(),
        "workspace_path": str(project_root),
        "task_input": "follow up on the uploaded file",
        "context_variables": {
            "chat_attachments": [],
            "historical_attachments": [
                {"name": "paper.pdf", "path": "user_data/paper.pdf", "preview_kind": "pdf", "size": len(b"%PDF-1.4\nmock")},
            ],
        },
    }

    out = await _read_dataset(state)

    assert out["result"] is not None
    assert out["result"]["status"] == "failed"
    assert out["result"]["error"] == "No CSV or XLSX dataset found. Upload one or more tabular files, or provide a valid dataset path."


@pytest.mark.asyncio
async def test_plan_analysis_merges_regression_intent_sections(monkeypatch):
    async def _fake_llm_call(_model, _system, _user, state=None):
        return '{"sections": ["distributions"]}'

    monkeypatch.setattr("app.agents.analysis.data_analysis.llm_call", _fake_llm_call)
    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"llm_model_fast": "fast"})())

    state = {
        **_base_state(),
        "context_variables": {
            "dataset_rel": "user_data/ratings.csv",
            "schema": {"columns": ["user_id", "item_id", "rating"]},
            "analysis_intent": "regression",
            "analysis_intent_reason": "User requested regression analysis.",
        },
    }

    out = await run.__globals__["_plan_analysis"](state)

    assert out["context_variables"]["sections"] == [
        "shape/dtypes",
        "missing values",
        "distributions",
        "correlations",
        "outliers",
    ]


@pytest.mark.asyncio
async def test_plan_analysis_merges_relationship_intent_sections(monkeypatch):
    async def _fake_llm_call(_model, _system, _user, state=None):
        return '{"sections": ["time series"]}'

    monkeypatch.setattr("app.agents.analysis.data_analysis.llm_call", _fake_llm_call)
    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"llm_model_fast": "fast"})())

    state = {
        **_base_state(),
        "context_variables": {
            "dataset_rel": "user_data/ratings.csv",
            "schema": {"columns": ["user_id", "item_id", "rating", "price"]},
            "analysis_intent": "relationship_analysis",
            "analysis_intent_reason": "User requested relationship analysis.",
        },
    }

    out = await run.__globals__["_plan_analysis"](state)

    assert out["context_variables"]["sections"] == [
        "shape/dtypes",
        "correlations",
        "distributions",
        "time series",
    ]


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


@pytest.mark.asyncio
async def test_read_dataset_uses_direct_path_when_present(tmp_path, monkeypatch):
    workspace_root = tmp_path / "workspaces"
    project_root = workspace_root / "p1"
    project_root.mkdir(parents=True)
    (project_root / "data.csv").write_text("a,b\n1,2\n")

    async def _fake_uv_run(_code, _workspace_path, timeout=30, sandbox=True):
        yield json.dumps(
            {
                "mode": "single",
                "shape": [1, 2],
                "rows": 1,
                "columns": ["a", "b"],
                "column_count": 2,
                "dtypes": {"a": "int64", "b": "int64"},
                "nulls": {"a": 0, "b": 0},
                "head": [{"a": 1, "b": 2}],
            }
        )

    monkeypatch.setattr("app.tools.execution.uv_executor.uv_run", _fake_uv_run)
    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"workspace_root": str(workspace_root)})())

    state = {
        **_base_state(),
        "workspace_path": str(project_root),
        "task_input": "data.csv",
    }

    out = await _read_dataset(state)

    assert out["result"] is None
    assert out["context_variables"]["dataset_mode"] == "single"
    assert out["context_variables"]["dataset_paths"] == ["data.csv"]
    assert out["context_variables"]["dataset_rel"] == "data.csv"


@pytest.mark.asyncio
async def test_read_dataset_resolves_csv_attachments_bundle(tmp_path, monkeypatch):
    workspace_root = tmp_path / "workspaces"
    project_root = workspace_root / "p1"
    user_data = project_root / "user_data"
    user_data.mkdir(parents=True)
    (user_data / "users.csv").write_text("user_id\n1\n")
    (user_data / "ratings.csv").write_text("user_id,item_id\n1,2\n")

    async def _fake_uv_run(_code, _workspace_path, timeout=30, sandbox=True):
        yield json.dumps(
            {
                "mode": "bundle",
                "total_files": 2,
                "total_rows": 2,
                "files": [
                    {
                        "name": "users.csv",
                        "path": "user_data/users.csv",
                        "shape": [1, 1],
                        "rows": 1,
                        "column_count": 1,
                        "columns": ["user_id"],
                        "dtypes": {"user_id": "int64"},
                        "nulls": {"user_id": 0},
                        "head": [{"user_id": 1}],
                    },
                    {
                        "name": "ratings.csv",
                        "path": "user_data/ratings.csv",
                        "shape": [1, 2],
                        "rows": 1,
                        "column_count": 2,
                        "columns": ["user_id", "item_id"],
                        "dtypes": {"user_id": "int64", "item_id": "int64"},
                        "nulls": {"user_id": 0, "item_id": 0},
                        "head": [{"user_id": 1, "item_id": 2}],
                    },
                ],
            }
        )

    monkeypatch.setattr("app.tools.execution.uv_executor.uv_run", _fake_uv_run)
    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"workspace_root": str(workspace_root)})())

    state = {
        **_base_state(),
        "workspace_path": str(project_root),
        "task_input": "EDA data tôi vừa gửi lên",
        "context_variables": {
            "chat_attachments": [
                {"name": "users.csv", "path": "user_data/users.csv", "preview_kind": "text", "size": 10},
                {"name": "ratings.csv", "path": "user_data/ratings.csv", "preview_kind": "text", "size": 20},
                {"name": "notes.txt", "path": "user_data/notes.txt", "preview_kind": "text", "size": 5},
            ]
        },
    }

    out = await _read_dataset(state)

    assert out["result"] is None
    assert out["context_variables"]["dataset_mode"] == "bundle"
    assert out["context_variables"]["dataset_paths"] == [
        "user_data/users.csv",
        "user_data/ratings.csv",
    ]
    assert out["context_variables"]["dataset_path_prompt"] == json.dumps([
        "user_data/users.csv",
        "user_data/ratings.csv",
    ])
    assert out["context_variables"]["schema"]["mode"] == "bundle"


@pytest.mark.asyncio
async def test_read_dataset_uses_historical_csv_attachments_when_current_turn_has_none(tmp_path, monkeypatch):
    workspace_root = tmp_path / "workspaces"
    project_root = workspace_root / "p1"
    user_data = project_root / "user_data"
    user_data.mkdir(parents=True)
    (user_data / "items.csv").write_text("item_id,price\n1,9.9\n")

    async def _fake_uv_run(_code, _workspace_path, timeout=30, sandbox=True):
        yield json.dumps(
            {
                "mode": "single",
                "shape": [1, 2],
                "rows": 1,
                "columns": ["item_id", "price"],
                "column_count": 2,
                "dtypes": {"item_id": "int64", "price": "float64"},
                "nulls": {"item_id": 0, "price": 0},
                "head": [{"item_id": 1, "price": 9.9}],
            }
        )

    monkeypatch.setattr("app.tools.execution.uv_executor.uv_run", _fake_uv_run)
    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"workspace_root": str(workspace_root)})())

    state = {
        **_base_state(),
        "workspace_path": str(project_root),
        "task_input": "phân tích sâu hơn phần giá",
        "context_variables": {
            "chat_attachments": [],
            "historical_attachments": [
                {"name": "items.csv", "path": "user_data/items.csv", "preview_kind": "text", "size": 18},
            ],
        },
    }

    out = await _read_dataset(state)

    assert out["result"] is None
    assert out["context_variables"]["dataset_paths"] == ["user_data/items.csv"]
    assert out["context_variables"]["dataset_rel"] == "user_data/items.csv"


@pytest.mark.asyncio
async def test_read_dataset_resolves_xlsx_attachments(tmp_path, monkeypatch):
    workspace_root = tmp_path / "workspaces"
    project_root = workspace_root / "p1"
    user_data = project_root / "user_data"
    user_data.mkdir(parents=True)
    (user_data / "items.xlsx").write_bytes(b"fake-xlsx")

    async def _fake_uv_run(_code, _workspace_path, timeout=30, sandbox=True):
        yield json.dumps(
            {
                "mode": "single",
                "shape": [2, 2],
                "rows": 2,
                "columns": ["item_id", "price"],
                "column_count": 2,
                "dtypes": {"item_id": "int64", "price": "float64"},
                "nulls": {"item_id": 0, "price": 0},
                "head": [{"item_id": 1, "price": 9.9}],
            }
        )

    monkeypatch.setattr("app.tools.execution.uv_executor.uv_run", _fake_uv_run)
    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"workspace_root": str(workspace_root)})())

    state = {
        **_base_state(),
        "workspace_path": str(project_root),
        "task_input": "EDA data tôi vừa gửi lên",
        "context_variables": {
            "chat_attachments": [
                {"name": "items.xlsx", "path": "user_data/items.xlsx", "preview_kind": "text", "size": 18},
            ]
        },
    }

    out = await _read_dataset(state)

    assert out["result"] is None
    assert out["context_variables"]["dataset_paths"] == ["user_data/items.xlsx"]
    assert out["context_variables"]["dataset_rel"] == "user_data/items.xlsx"


@pytest.mark.asyncio
async def test_execute_sections_retries_without_plotting_libs(monkeypatch):
    calls = {"n": 0}

    async def _fake_llm_call(_model, system, user, state=None):
        calls["n"] += 1
        if calls["n"] == 1:
            return "import matplotlib.pyplot as plt\nprint('first try')"
        assert "plotting libraries are unavailable in runtime environment" in system
        return "print('rows=10\\ncolumns=3')"

    class _ValidationResult:
        def __init__(self):
            self.valid = True
            self.errors = []

    async def _fake_uv_run(code, _workspace_path, timeout=120, sandbox=True):
        if "matplotlib" in code:
            yield "Traceback (most recent call last):\n"
            yield "ModuleNotFoundError: No module named 'matplotlib'\n"
            return
        yield "rows=10\ncolumns=3\n"

    monkeypatch.setattr("app.agents.analysis.data_analysis.llm_call", _fake_llm_call)
    monkeypatch.setattr("app.tools.validation.code_validator.validate_code", lambda _code: _ValidationResult())
    monkeypatch.setattr("app.tools.execution.uv_executor.uv_run", _fake_uv_run)
    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"llm_model_fast": "fast"})())

    state = {
        **_base_state(),
        "context_variables": {
            "sections": ["distributions"],
            "dataset_path_prompt": "data.csv",
            "dataset_rel": "data.csv",
            "schema": {"columns": ["a", "b"]},
        },
    }

    out = await _execute_sections(state)

    outputs = out["context_variables"]["section_outputs"]
    assert calls["n"] == 2
    assert outputs[0]["section"] == "distributions"
    assert outputs[0]["success"] is True
    assert "rows=10" in outputs[0]["output"]
    assert outputs[0]["code"] == "print('rows=10\\ncolumns=3')"


@pytest.mark.asyncio
async def test_read_dataset_fails_when_no_dataset_source(tmp_path, monkeypatch):
    workspace_root = tmp_path / "workspaces"
    project_root = workspace_root / "p1"
    project_root.mkdir(parents=True)

    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"workspace_root": str(workspace_root)})())

    state = {
        **_base_state(),
        "workspace_path": str(project_root),
        "task_input": "EDA data tôi vừa gửi lên",
        "context_variables": {
            "chat_attachments": [
                {"name": "paper.pdf", "path": "user_data/paper.pdf", "preview_kind": "pdf", "size": 10},
            ]
        },
    }

    out = await _read_dataset(state)

    assert out["result"]["status"] == "failed"
    assert out["result"]["error"] == "No CSV or XLSX dataset found. Upload one or more tabular files, or provide a valid dataset path."


@pytest.mark.asyncio
async def test_read_dataset_surfaces_executor_error_when_output_is_not_json(tmp_path, monkeypatch):
    workspace_root = tmp_path / "workspaces"
    project_root = workspace_root / "p1"
    project_root.mkdir(parents=True)
    (project_root / "data.csv").write_text("a,b\n1,2\n")

    async def _fake_uv_run(_code, _workspace_path, timeout=30, sandbox=True):
        yield "warning: noisy preamble\n"
        yield "Traceback (most recent call last):\n"
        yield '  File "/tmp/.tmp_script.py", line 1, in <module>\n'
        yield "ImportError: Import denied: urllib.parse (sandbox)\n"

    monkeypatch.setattr("app.tools.execution.uv_executor.uv_run", _fake_uv_run)
    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"workspace_root": str(workspace_root)})())

    state = {
        **_base_state(),
        "workspace_path": str(project_root),
        "task_input": "data.csv",
    }

    out = await _read_dataset(state)

    assert out["result"]["status"] == "failed"
    assert out["result"]["error"] == "ImportError: Import denied: urllib.parse (sandbox)"


@pytest.mark.asyncio
async def test_write_report_persists_notebook_and_script_artifacts(tmp_path):
    project_root = tmp_path / "workspaces" / "p1"
    project_root.mkdir(parents=True)

    state = {
        **_base_state(),
        "workspace_path": str(project_root),
        "context_variables": {
            "dataset_rel": "data.csv",
            "schema": {"shape": [2, 2], "columns": ["a", "b"]},
            "section_outputs": [
                {
                    "section": "overview",
                    "success": True,
                    "output": "rows=2\nOBSERVED: rows: 2\nLIMITATION: only preview rows were available\n",
                    "code": "print('rows=2')",
                }
            ],
            "section_findings": [
                {
                    "section": "overview",
                    "finding": "rows=2",
                    "confidence": "low",
                    "interpretation": "Sample is shallow.",
                    "evidence_metrics": ["rows=2"],
                    "observed": ["rows: 2"],
                    "limitations": ["only preview rows were available"],
                    "next_checks": ["inspect full dataset"],
                    "success": True,
                }
            ],
            "analysis_limitations": ["only preview rows were available"],
            "recommended_next_cuts": ["inspect full dataset"],
            "apa_formatted_results": [],
            "apa_figure_captions": [],
            "agent_run_uuid": "run_1",
        },
    }

    out = await _write_report(state)

    notebook_path = project_root / "notebook" / "eda.ipynb"
    script_path = project_root / "notebook" / "eda.py"
    report_path = project_root / "deliverables" / "eda_report.md"
    stats_path = project_root / "deliverables" / "stats.json"

    assert notebook_path.exists()
    assert script_path.exists()
    assert report_path.exists()
    assert stats_path.exists()

    notebook = json.loads(notebook_path.read_text())
    markdown_cells = [cell for cell in notebook["cells"] if cell.get("cell_type") == "markdown"]
    code_cells = [cell for cell in notebook["cells"] if cell.get("cell_type") == "code"]
    assert any("# EDA Notebook\n" in "".join(cell.get("source", [])) for cell in markdown_cells)
    assert any(
        "".join(cell.get("source", []))
        == "## Top Insights\n- **overview** [low]: rows=2\n  - Interpretation: Sample is shallow.\n  - Evidence: rows=2\n"
        for cell in markdown_cells
    )
    overview_code = next(
        "".join(cell.get("source", [])) for cell in code_cells if "# --- overview ---\n" in "".join(cell.get("source", []))
    )
    assert "print('rows=2')" in overview_code
    assert notebook["metadata"]["kernelspec"]["name"] == "python3"
    assert "print('rows=2')" in script_path.read_text()

    report = report_path.read_text()
    assert "## Top Insights" in report
    assert "## Analysis Limitations" in report
    assert "## Recommended Next Cuts" in report
    assert "only preview rows were available" in report

    stats = json.loads(stats_path.read_text())
    assert stats["section_findings"][0]["confidence"] == "low"
    assert stats["analysis_limitations"] == ["only preview rows were available"]
    assert stats["recommended_next_cuts"] == ["inspect full dataset"]
    assert stats["evidence"][0]["metrics"] == ["rows=2"]
    assert stats["artifacts"][:4] == [
        "notebook/eda.ipynb",
        "notebook/eda.py",
        "deliverables/eda_report.md",
        "deliverables/stats.json",
    ]

    manifest = out["context_variables"]["artifact_manifest"]
    assert [item["path"] for item in manifest["artifacts"][:4]] == [
        "notebook/eda.ipynb",
        "notebook/eda.py",
        "deliverables/eda_report.md",
        "deliverables/stats.json",
    ]


@pytest.mark.asyncio
async def test_write_report_generates_bundle_figure_artifacts_and_notebook_previews(tmp_path):
    project_root = tmp_path / "workspaces" / "p1"
    project_root.mkdir(parents=True)

    state = {
        **_base_state(),
        "workspace_path": str(project_root),
        "context_variables": {
            "dataset_rel": "user_data/users.csv, user_data/items.csv",
            "schema": {
                "mode": "bundle",
                "total_files": 2,
                "files": [
                    {
                        "name": "users.csv",
                        "path": "user_data/users.csv",
                        "rows": 10,
                        "column_count": 2,
                        "columns": ["user_id", "country"],
                        "nulls": {"user_id": 0, "country": 1},
                    },
                    {
                        "name": "items.csv",
                        "path": "user_data/items.csv",
                        "rows": 6,
                        "column_count": 3,
                        "columns": ["item_id", "category", "price"],
                        "nulls": {"item_id": 0, "category": 0, "price": 2},
                    },
                ],
            },
            "section_outputs": [
                {
                    "section": "shape/dtypes",
                    "success": True,
                    "output": "rows: 16\nSHAPE_DTYPES_SUMMARY: rows: 16\nLIMITATION: bundle rows are aggregated\n",
                    "code": "print('rows: 16')",
                }
            ],
            "section_findings": [
                {
                    "section": "shape/dtypes",
                    "finding": "rows: 16",
                    "confidence": "low",
                    "interpretation": "Bundle rows are only a coarse summary.",
                    "evidence_metrics": ["rows: 16"],
                    "observed": ["rows: 16"],
                    "limitations": ["bundle rows are aggregated"],
                    "next_checks": ["join shared ids"],
                    "success": True,
                }
            ],
            "analysis_limitations": ["bundle rows are aggregated"],
            "recommended_next_cuts": ["join shared ids"],
            "apa_formatted_results": [],
            "apa_figure_captions": [],
            "agent_run_uuid": "run_2",
        },
    }

    out = await _write_report(state)

    notebook_path = project_root / "notebook" / "eda.ipynb"
    report_path = project_root / "deliverables" / "eda_report.md"
    stats_path = project_root / "deliverables" / "stats.json"
    bundle_figure = project_root / "figures" / "eda_bundle_overview.svg"
    nulls_figure = project_root / "figures" / "eda_missing_values.svg"

    assert bundle_figure.exists()
    assert nulls_figure.exists()
    assert "<svg" in bundle_figure.read_text()
    assert "<svg" in nulls_figure.read_text()

    notebook = json.loads(notebook_path.read_text())
    html_outputs = [
        output["data"]["text/html"]
        for cell in notebook["cells"]
        if cell.get("cell_type") == "code"
        for output in cell.get("outputs", [])
        if output.get("output_type") == "display_data" and "text/html" in output.get("data", {})
    ]
    assert any("eda_bundle_overview.svg" in html_output for html_output in html_outputs)
    assert any("eda_missing_values.svg" in html_output for html_output in html_outputs)
    assert any(
        cell.get("cell_type") == "code" and "# --- shape/dtypes ---\n" in "".join(cell.get("source", []))
        for cell in notebook["cells"]
    )

    report = report_path.read_text()
    assert "## Top Insights" in report
    assert "## Analysis Limitations" in report
    assert "## Recommended Next Cuts" in report
    assert "## Figures" in report
    assert "../figures/eda_bundle_overview.svg" in report
    assert "../figures/eda_missing_values.svg" in report
    assert "bundle rows are aggregated" in report

    stats = json.loads(stats_path.read_text())
    assert stats["figures"] == ["eda_bundle_overview.svg", "eda_missing_values.svg"]
    assert stats["artifacts"][:4] == [
        "notebook/eda.ipynb",
        "notebook/eda.py",
        "deliverables/eda_report.md",
        "deliverables/stats.json",
    ]
    assert stats["section_findings"][0]["confidence"] == "low"
    assert stats["analysis_limitations"] == ["bundle rows are aggregated"]
    assert stats["recommended_next_cuts"] == ["join shared ids"]

@pytest.mark.asyncio
async def test_generate_apa_figure_caption_handles_generated_svg_and_report_includes_caption(tmp_path, monkeypatch):
    project_root = tmp_path / "workspaces" / "p1"
    figures_dir = project_root / "figures"
    figures_dir.mkdir(parents=True)
    (figures_dir / "eda_missing_values.svg").write_text("<svg></svg>")

    async def _fake_llm_call(_model, _system, _user, state=None):
        return "Figure 1. Missing values are concentrated in a small set of columns."

    monkeypatch.setattr("app.agents.analysis.data_analysis.llm_call", _fake_llm_call)
    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"llm_model_fast": "fast"})())

    state = {
        **_base_state(),
        "workspace_path": str(project_root),
        "context_variables": {
            "dataset_rel": "data.csv",
            "schema": {"shape": [2, 2], "columns": ["a", "b"], "nulls": {"a": 1, "b": 0}},
            "section_outputs": [
                {
                    "section": "missing values",
                    "success": True,
                    "output": "Missing summary\nMISSING_VALUES_SUMMARY: a=1\n",
                    "code": "print('missing')",
                }
            ],
            "section_findings": [
                {
                    "section": "missing values",
                    "finding": "a=1",
                    "confidence": "medium",
                    "interpretation": "Missingness is localized.",
                    "evidence_metrics": ["a=1"],
                    "observed": ["a=1"],
                    "limitations": [],
                    "next_checks": [],
                    "success": True,
                }
            ],
            "analysis_limitations": [],
            "recommended_next_cuts": [],
            "apa_formatted_results": [],
            "apa_figure_captions": [],
            "agent_run_uuid": "run_svg",
        },
    }

    captioned = await run.__globals__["_generate_apa_figure_caption"](state)
    assert captioned["context_variables"]["apa_figure_captions"] == [
        {
            "figure": "eda_missing_values.svg",
            "caption": "Figure 1. Missing values are concentrated in a small set of columns.",
        }
    ]

    written = await _write_report(captioned)
    report = (project_root / "deliverables" / "eda_report.md").read_text()
    assert "../figures/eda_missing_values.svg" in report
    assert "Figure 1. Missing values are concentrated in a small set of columns." in report


