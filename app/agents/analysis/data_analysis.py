from __future__ import annotations

import json
import os
import re

from app.agents.common._helpers import llm_call, strip_code_fences, workspace_root
from app.agents.common.contracts import AgentResult
from app.agents.common.prompts import format_prompt, load_prompt
from app.agents.runtime.state import AgentState
from app.core.config import get_settings


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _parse_sections(raw: str) -> list[str]:
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        try:
            return json.loads(match.group()).get("sections", [])
        except json.JSONDecodeError:
            pass
    return ["overview", "distributions", "correlations", "missing_values", "outliers"]


def _has_error(output: str) -> bool:
    return any(kw in output for kw in ("Traceback (most recent call last)", "\nError:", "[TIMEOUT", "SyntaxError:"))


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------


async def _read_dataset(state: AgentState) -> AgentState:
    """Validate dataset path and extract schema preview."""
    from app.core.workspace import resolve_safe_path
    from app.tools.execution.uv_executor import uv_run

    settings = get_settings()
    dataset_rel = state["task_input"].strip()

    try:
        dataset_abs = resolve_safe_path(
            state["project_uuid"], dataset_rel, settings.workspace_root
        )
    except ValueError as exc:
        return {
            **state,
            "result": AgentResult(
                agent_name="data_analysis",
                status="failed",
                output={},
                error=f"Invalid dataset path: {exc}",
            ).model_dump(),
        }

    if not os.path.exists(dataset_abs):
        return {
            **state,
            "result": AgentResult(
                agent_name="data_analysis",
                status="failed",
                output={},
                error=f"Dataset file not found: {dataset_rel}",
            ).model_dump(),
        }

    preview_code = f"""
import pandas as pd, json, sys
try:
    df = pd.read_csv({dataset_abs!r})
    info = {{
        "shape": list(df.shape),
        "columns": list(df.columns),
        "dtypes": {{c: str(t) for c, t in df.dtypes.items()}},
        "nulls": df.isnull().sum().to_dict(),
        "head": df.head(3).to_dict(orient='records'),
    }}
    print(json.dumps(info))
except Exception as e:
    print(json.dumps({{"error": str(e)}}))
"""
    output_chunks: list[str] = []
    async for chunk in uv_run(preview_code, state["workspace_path"], timeout=30):
        output_chunks.append(chunk)
    raw = "".join(output_chunks)
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    schema: dict = json.loads(m.group()) if m else {}

    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "dataset_path": dataset_abs,
            "dataset_rel": dataset_rel,
            "schema": schema,
        },
        "current_step": "read_dataset",
    }


async def _plan_analysis(state: AgentState) -> AgentState:
    settings = get_settings()
    cv = state["context_variables"]
    prompt = load_prompt("data_analysis", "plan_analysis")
    p = format_prompt(
        prompt,
        dataset_path=cv.get("dataset_rel", ""),
        schema_preview=json.dumps(cv.get("schema", {}))[:800],
    )
    raw = await llm_call(settings.llm_model_fast, p["system"], p["user"], state=state)
    sections = _parse_sections(raw)
    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "sections": sections,
        },
        "current_step": "plan_analysis",
    }


async def _execute_sections(state: AgentState) -> AgentState:
    from app.tools.execution.uv_executor import uv_run
    from app.tools.validation.code_validator import validate_code

    settings = get_settings()
    cv = state["context_variables"]
    sections: list[str] = cv.get("sections", [])
    section_outputs: list[dict] = []

    for section in sections:
        prompt = load_prompt("data_analysis", "generate_eda_code")
        p = format_prompt(
            prompt,
            section_name=section,
            dataset_path=cv.get("dataset_path", cv.get("dataset_rel", "")),
            schema=json.dumps(cv.get("schema", {}))[:600],
        )
        code = strip_code_fences(
            await llm_call(settings.llm_model_fast, p["system"], p["user"], state=state)
        )

        vr = validate_code(code)
        if not vr.valid:
            section_outputs.append(
                {"section": section, "output": f"VALIDATION_FAILED: {vr.errors}", "success": False}
            )
            continue

        from app.agents.execution.auto_experiment import _parse_llm_review

        review_prompt = load_prompt("data_analysis", "llm_review")
        rp = format_prompt(review_prompt, section_name=section, code=code)
        raw_review = await llm_call(settings.llm_model_fast, rp["system"], rp["user"], state=state)
        approved, issues = _parse_llm_review(raw_review)
        if not approved:
            section_outputs.append(
                {"section": section, "output": f"LLM_REVIEW_FAILED: {issues[:500]}", "success": False}
            )
            continue

        output_chunks: list[str] = []
        async for chunk in uv_run(code, state["workspace_path"], timeout=120):
            output_chunks.append(chunk)
        output = "".join(output_chunks)
        success = not _has_error(output)
        section_outputs.append({"section": section, "output": output[:2000], "success": success})

    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "section_outputs": section_outputs,
        },
        "current_step": "execute_sections",
    }


async def _format_apa_results(state: AgentState) -> AgentState:
    settings = get_settings()
    cv = state["context_variables"]
    section_outputs: list[dict] = cv.get("section_outputs", [])
    apa_formatted: list[dict] = []

    for so in section_outputs:
        if not so.get("success"):
            apa_formatted.append({"section": so["section"], "apa": "Section failed — no APA results available."})
            continue
        prompt = load_prompt("data_analysis", "apa_results")
        p = format_prompt(
            prompt,
            section_name=so["section"],
            raw_output=so.get("output", "")[:1500],
        )
        try:
            raw = await llm_call(settings.llm_model_fast, p["system"], p["user"], state=state)
        except Exception:
            raw = None
        apa_formatted.append({"section": so["section"], "apa": (raw or "").strip()})

    return {
        **state,
        "context_variables": {
            **cv,
            "apa_formatted_results": apa_formatted,
        },
        "current_step": "format_apa_results",
    }


async def _generate_apa_figure_caption(state: AgentState) -> AgentState:
    settings = get_settings()
    cv = state["context_variables"]
    figures_dir = os.path.join(state["workspace_path"], "figures")
    figures = [f for f in os.listdir(figures_dir) if f.startswith("eda_")] if os.path.isdir(figures_dir) else []
    section_outputs: list[dict] = cv.get("section_outputs", [])
    captions: list[dict] = []

    for i, fig in enumerate(figures):
        section_name = fig.replace("eda_", "").replace(".png", "").replace("_", " ")
        section_ctx = next((so["output"][:500] for so in section_outputs if so["section"] == section_name), "")
        prompt = load_prompt("data_analysis", "apa_figure_caption")
        p = format_prompt(
            prompt,
            figure_name=fig,
            section_name=section_name,
            section_output_context=section_ctx,
        )
        try:
            raw = await llm_call(settings.llm_model_fast, p["system"], p["user"], state=state)
        except Exception:
            raw = None
        captions.append({"figure": fig, "caption": (raw or "").strip()})

    return {
        **state,
        "context_variables": {
            **cv,
            "apa_figure_captions": captions,
        },
        "current_step": "generate_apa_figure_caption",
    }


async def _write_report(state: AgentState) -> AgentState:
    from app.tools.filesystem_tool import write_file

    cv = state["context_variables"]
    ws_root = workspace_root(state["workspace_path"])
    pid = state["project_uuid"]

    # List figures generated
    figures_dir = os.path.join(state["workspace_path"], "figures")
    figures = [f for f in os.listdir(figures_dir) if f.startswith("eda_")] if os.path.isdir(figures_dir) else []

    lines = [f"# EDA Report\n\n**Dataset:** {cv.get('dataset_rel', '')}\n"]
    schema = cv.get("schema", {})
    if schema:
        lines.append(f"**Shape:** {schema.get('shape', 'N/A')}  \n")
        lines.append(f"**Columns:** {', '.join(str(c) for c in schema.get('columns', []))}\n")

    for so in cv.get("section_outputs", []):
        icon = "✓" if so.get("success") else "✗"
        lines.append(f"\n## {icon} {so['section']}\n")
        lines.append(f"```\n{so['output'][:800]}\n```\n")

    apa_results = cv.get("apa_formatted_results", [])
    if apa_results:
        lines.append("\n## APA-Formatted Results\n")
        for ar in apa_results:
            lines.append(f"### {ar['section']}\n")
            lines.append(f"{ar['apa']}\n")

    if figures:
        lines.append("\n## Figures\n")
        apa_captions = cv.get("apa_figure_captions", [])
        cap_map = {c["figure"]: c["caption"] for c in apa_captions}
        for fig in figures:
            lines.append(f"![{fig}](../figures/{fig})\n")
            caption = cap_map.get(fig, "")
            if caption:
                lines.append(f"*{caption}*\n")

    await write_file(pid, "deliverables/eda_report.md", "\n".join(lines), ws_root)

    # stats.json
    stats = {
        "dataset": cv.get("dataset_rel", ""),
        "schema": cv.get("schema", {}),
        "sections_run": len(cv.get("section_outputs", [])),
        "sections_success": sum(1 for s in cv.get("section_outputs", []) if s.get("success")),
        "figures": figures,
    }
    await write_file(
        pid,
        "deliverables/stats.json",
        json.dumps(stats, indent=2, ensure_ascii=False),
        ws_root,
    )
    return {**state, "current_step": "write_report"}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


async def run(state: AgentState) -> AgentState:
    """Data Analysis agent — EDA with uv executor, saves figures and report with APA formatting."""
    try:
        state = await _read_dataset(state)
        if state.get("result") is not None:
            return state  # early exit from case_not_resolved in _read_dataset
        state = await _plan_analysis(state)
        state = await _execute_sections(state)
        state = await _format_apa_results(state)
        state = await _generate_apa_figure_caption(state)
        state = await _write_report(state)
        cv = state["context_variables"]
        success = sum(1 for s in cv.get("section_outputs", []) if s.get("success"))
        total = len(cv.get("section_outputs", []))
        sections = cv.get("section_outputs", [])
        section_rows = []
        for s in sections:
            icon = "✅" if s.get("success") else "❌"
            section_rows.append(f"| {s.get('name', 'unknown')} | {icon} |")
        step_table = "\n".join(["| Section | Status |", "|---------|--------|"] + section_rows)
        dataset = cv.get("dataset_rel", "Unknown dataset")
        schema = cv.get("schema", {})
        schema_info = f"{schema.get('columns', 'N/A')} columns, {schema.get('rows', 'N/A')} rows" if schema else "N/A"
        first_output = ""
        for s in sections:
            if s.get("success") and s.get("output"):
                first_output = s["output"][:500]
                break
        lines = [
            f"# Exploratory Data Analysis\n\n",
            f"**Dataset:** {dataset}  |  **{success}/{total} sections** complete\n\n",
            f"## Section Results\n{step_table}\n\n",
        ]
        if first_output:
            lines.append(f"## Key Findings\n{first_output}\n")
        summary = "".join(lines)
        if len(summary) > 3000:
            summary = summary[:3000]
        result = AgentResult(
            agent_name="data_analysis",
            status="success",
            output={
                "summary": summary,
                "analysis_results": sections,
            },
            files=["deliverables/eda_report.md", "deliverables/stats.json"],
            token_usage={},
            error=None,
        )
        return {**state, "result": result.model_dump()}
    except Exception as exc:  # noqa: BLE001
        return {
            **state,
            "result": AgentResult(
                agent_name="data_analysis",
                status="failed",
                output={},
                error=f"Data Analysis failed: {exc}",
            ).model_dump(),
        }


# Register
from app.agents import registry  # noqa: E402

registry.register("data_analysis", run)
