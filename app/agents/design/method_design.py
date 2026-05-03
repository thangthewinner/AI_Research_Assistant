from __future__ import annotations

import json
import os

from app.agents.common._helpers import llm_call, workspace_root
from app.agents.common.contracts import AgentResult
from app.agents.common.prompts import format_prompt, load_prompt
from app.agents.runtime.state import AgentState
from app.core.config import get_settings


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------


async def _load_context(state: AgentState) -> AgentState:
    from app.memory.memory_cache import get_paper_memory, get_code_memory
    from app.tools.filesystem_tool import read_file

    ws_root = workspace_root(state["workspace_path"])
    pid = state["project_uuid"]

    try:
        idea_proposal = await read_file(pid, "user_data/idea_proposal.md", ws_root)
    except FileNotFoundError:
        idea_proposal = state["task_input"]

    try:
        papers_raw = await read_file(pid, "search_results/papers.json", ws_root)
        papers: list[dict] = json.loads(papers_raw)
    except (FileNotFoundError, json.JSONDecodeError):
        papers = []

    pm = get_paper_memory(state["workspace_path"])
    cm = get_code_memory(state["workspace_path"])
    paper_ctx = pm.query_paper(state["project_topic"], n_results=8)
    code_ctx = cm.query_snippet(state["project_topic"], n_results=5)

    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "idea_proposal": idea_proposal,
            "papers": papers,
            "paper_memory_context": "\n".join(r["doc"][:400] for r in paper_ctx),
            "code_memory_context": "\n".join(r["doc"][:300] for r in code_ctx),
        },
        "current_step": "load_context",
    }


async def _design_architecture(state: AgentState) -> AgentState:
    settings = get_settings()
    cv = state["context_variables"]
    prompt = load_prompt("method_design", "design_architecture")
    p = format_prompt(
        prompt,
        idea_description=cv.get("idea_proposal", "")[:2000],
        code_memory_context=cv.get("code_memory_context", ""),
    )
    architecture = await llm_call(settings.llm_model_heavy, p["system"], p["user"], state=state)
    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "architecture": architecture,
        },
        "current_step": "design_architecture",
    }


async def _design_algorithm(state: AgentState) -> AgentState:
    settings = get_settings()
    cv = state["context_variables"]
    prompt = load_prompt("method_design", "design_algorithm")
    p = format_prompt(
        prompt,
        architecture=cv.get("architecture", "")[:2000],
        paper_memory_context=cv.get("paper_memory_context", ""),
    )
    algorithm = await llm_call(settings.llm_model_heavy, p["system"], p["user"], state=state)
    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "algorithm": algorithm,
        },
        "current_step": "design_algorithm",
    }


async def _assess_evidence_quality(state: AgentState) -> AgentState:
    settings = get_settings()
    cv = state["context_variables"]
    papers: list[dict] = cv.get("papers", [])
    papers_context = "\n".join(
        f"- {p.get('title', '')} ({p.get('year', '')}) [{p.get('venue', 'unknown')}]"
        for p in papers[:20]
    )
    prompt = load_prompt("method_design", "assess_evidence_quality")
    p = format_prompt(
        prompt,
        architecture=cv.get("architecture", "")[:2000],
        algorithm=cv.get("algorithm", "")[:2000],
        papers_context=papers_context,
    )
    assessment = await llm_call(settings.llm_model_fast, p["system"], p["user"], state=state)
    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "evidence_quality": assessment,
        },
        "current_step": "assess_evidence_quality",
    }


async def _generate_method_tradeoffs(state: AgentState) -> AgentState:
    settings = get_settings()
    cv = state["context_variables"]
    prompt = load_prompt("method_design", "generate_method_tradeoffs")
    p = format_prompt(
        prompt,
        architecture=cv.get("architecture", "")[:2000],
        algorithm=cv.get("algorithm", "")[:2000],
        evidence_quality=cv.get("evidence_quality", ""),
    )
    tradeoffs = await llm_call(settings.llm_model_fast, p["system"], p["user"], state=state)
    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "method_tradeoffs": tradeoffs,
        },
        "current_step": "generate_method_tradeoffs",
    }


async def _write_files(state: AgentState) -> AgentState:
    from app.tools.filesystem_tool import write_file
    from app.tools.latex_tool import generate_bib

    cv = state["context_variables"]
    ws_root = workspace_root(state["workspace_path"])
    pid = state["project_uuid"]

    # method_design.md
    method_content = (
        "# Method Design\n\n"
        f"## Architecture\n\n{cv.get('architecture', '')}\n\n"
        f"## Algorithm\n\n{cv.get('algorithm', '')}\n"
    )
    await write_file(pid, "user_data/method_design.md", method_content, ws_root)

    # architecture_diagram.md — Mermaid extracted from architecture
    await write_file(
        pid,
        "user_data/architecture_diagram.md",
        f"# Architecture Diagram\n\n{cv.get('architecture', '')}",
        ws_root,
    )

    # evidence_quality.md — GRADE assessment
    await write_file(
        pid,
        "user_data/evidence_quality.md",
        f"# Evidence Quality Assessment\n\n{cv.get('evidence_quality', 'No assessment available.')}",
        ws_root,
    )

    # method_tradeoffs.md — tradeoff analysis
    await write_file(
        pid,
        "user_data/method_tradeoffs.md",
        f"# Method Tradeoffs\n\n{cv.get('method_tradeoffs', 'No tradeoff analysis available.')}",
        ws_root,
    )

    # references.bib
    papers: list[dict] = cv.get("papers", [])
    if papers:
        latex_dir = os.path.join(state["workspace_path"], "writing_space", "latex")
        os.makedirs(latex_dir, exist_ok=True)
        generate_bib(papers, latex_dir)

    return {**state, "current_step": "write_files"}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


async def run(state: AgentState) -> AgentState:
    """Method Design agent — designs architecture and algorithm from idea proposal."""
    try:
        state = await _load_context(state)
        state = await _design_architecture(state)
        state = await _design_algorithm(state)
        state = await _assess_evidence_quality(state)
        state = await _generate_method_tradeoffs(state)
        state = await _write_files(state)
        cv = state["context_variables"]
        arch = cv.get("architecture", "")
        algo = cv.get("algorithm", "")
        eq = cv.get("evidence_quality", "")
        tradeoffs = cv.get("method_tradeoffs", "")
        lines = [
            "# Method Design\n\n",
            f"## Architecture\n{arch[:800]}\n\n",
            f"## Algorithm\n{algo[:500]}\n\n",
            f"## Evidence Quality\n{eq}\n\n",
            f"## Trade-offs\n{tradeoffs}",
        ]
        summary = "".join(lines)
        if len(summary) > 3000:
            summary = summary[:3000]
        result = AgentResult(
            agent_name="method_design",
            status="success",
            output={
                "summary": summary,
                "architecture": arch,
                "algorithm": algo,
                "evidence_quality": eq,
                "method_tradeoffs": tradeoffs,
            },
            files=[
                "user_data/method_design.md",
                "user_data/architecture_diagram.md",
                "user_data/evidence_quality.md",
                "user_data/method_tradeoffs.md",
                "writing_space/latex/references.bib",
            ],
        )
        return {
            **state,
            "result": result.model_dump(),
        }
    except Exception as exc:  # noqa: BLE001
        result = AgentResult(
            agent_name="method_design",
            status="failed",
            output={},
            error=f"Method Design failed: {exc}",
        )
        return {
            **state,
            "result": result.model_dump(),
        }


# Register
from app.agents import registry  # noqa: E402

registry.register("method_design", run)
