from __future__ import annotations

import json
import os
import re
import shutil

from app.agents.common._helpers import (
    extract_key_results,
    format_refs,
    llm_call,
    prune_context,
    query_paper_memory,
    workspace_root,
)
from app.agents.common.base import case_not_resolved, case_partial, case_resolved
from app.agents.common.contracts import AgentResult
from app.agents.common.prompts import format_prompt, load_prompt
from app.agents.runtime.state import AgentState
from app.core.config import get_settings


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _build_paper_summary(state: AgentState) -> str:
    cv = state["context_variables"]
    parts = [
        f"Topic: {state['project_topic']}",
        f"Method: {cv.get('methodology_content', '')[:500]}",
        f"Key results: {extract_key_results(cv.get('results', {}))}",
    ]
    return "\n".join(parts)


async def _write_section_node(
    state: AgentState, section_name: str, **prompt_kwargs: str
) -> AgentState:
    """Generic section writer — loads prompt, calls LLM, writes .tex file."""
    settings = get_settings()
    prompt = load_prompt("paper_writing", section_name)
    try:
        p = format_prompt(prompt, **prompt_kwargs)
    except KeyError as exc:
        raise ValueError(
            f"Prompt '{section_name}' missing placeholder {exc}. "
            f"Update caller kwargs or paper_writing.yaml."
        ) from exc

    venue_style = state.get("context_variables", {}).get("venue_style", "")
    if venue_style:
        p["system"] = f"{venue_style}\n\n{p['system']}"

    content = await llm_call(settings.llm_model_heavy, p["system"], p["user"], state=state)

    latex_dir = os.path.join(state["workspace_path"], "writing_space", "latex")
    from app.tools.latex_tool import write_section

    write_section(latex_dir, section_name, content)

    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            f"{section_name}_content": content,
        },
        "current_step": f"write_{section_name}",
    }


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------


async def _load_inputs(state: AgentState) -> AgentState:
    from app.tools.filesystem_tool import read_file

    ws_root = workspace_root(state["workspace_path"])
    pid = state["project_uuid"]

    async def _try(path: str) -> str:
        try:
            return await read_file(pid, path, ws_root)
        except FileNotFoundError:
            return ""

    method_design = await _try("user_data/method_design.md")
    survey_summary = await _try("search_results/survey_summary.md")
    results_raw = await _try("notebook/results.json")

    results: dict = {}
    if results_raw:
        try:
            results = json.loads(results_raw)
        except json.JSONDecodeError:
            pass

    papers_raw = await _try("search_results/papers.json")
    papers: list[dict] = []
    if papers_raw:
        try:
            papers = json.loads(papers_raw)
        except json.JSONDecodeError:
            pass

    figures_dir = os.path.join(state["workspace_path"], "figures")
    figures = os.listdir(figures_dir) if os.path.isdir(figures_dir) else []

    cv = prune_context({
        **state["context_variables"],
        "method_design": method_design,
        "survey_summary": survey_summary,
        "results": results,
        "papers": papers,
        "figures_list": figures,
    })

    return {
        **state,
        "context_variables": cv,
        "current_step": "load_inputs",
    }


async def _assemble_latex(state: AgentState) -> AgentState:
    from app.tools.latex_tool import copy_template_to_project, generate_bib

    latex_dir = os.path.join(state["workspace_path"], "writing_space", "latex")
    os.makedirs(latex_dir, exist_ok=True)

    # Copy bundled template if it exists
    template_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "templates", "latex")
    if os.path.isdir(template_dir):
        copy_template_to_project(template_dir, latex_dir)
        main_tex = os.path.join(latex_dir, "main.tex")
        if os.path.isfile(main_tex):
            with open(main_tex) as f:
                content = f.read()
            content = content.replace(
                "PAPER_TITLE", state["project_topic"] or "AI Research Assistant"
            )
            with open(main_tex, "w") as f:
                f.write(content)

    # Generate bib
    papers: list[dict] = state["context_variables"].get("papers", [])
    if papers:
        generate_bib(papers, latex_dir)

    return {**state, "current_step": "assemble_latex"}


async def _compile_pdf(state: AgentState) -> AgentState:
    from app.tools.latex_tool import compile_pdf

    settings = get_settings()
    latex_dir = os.path.join(state["workspace_path"], "writing_space", "latex")
    deliverables_dir = os.path.join(state["workspace_path"], "deliverables")
    os.makedirs(deliverables_dir, exist_ok=True)

    success = False
    log = ""
    for _attempt in range(3):
        success, log = compile_pdf(latex_dir, compiler=settings.latex_compiler)
        if success:
            pdf_src = os.path.join(latex_dir, "main.pdf")
            pdf_dst = os.path.join(deliverables_dir, "paper.pdf")
            if os.path.exists(pdf_src):
                shutil.copy2(pdf_src, pdf_dst)
            break

    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "pdf_success": success,
            "compile_log": log,
        },
        "current_step": "compile_pdf",
    }


_VALID_VENUES = frozenset({"neurips", "iclr", "pami", "arxiv"})


async def _select_venue(state: AgentState) -> AgentState:
    cv = state["context_variables"]
    venue = cv.get("venue", "")
    if not venue:
        task_input = state.get("task_input", "").lower()
        for v in _VALID_VENUES:
            if v in task_input:
                venue = v
                break
        if not venue:
            venue = "arxiv"

    if venue not in _VALID_VENUES:
        venue = "arxiv"

    try:
        style = load_prompt("paper_writing", f"venue_style_{venue}")
        venue_style = style.get("system", "")
    except KeyError:
        venue_style = ""

    return {
        **state,
        "context_variables": {**cv, "venue": venue, "venue_style": venue_style},
        "current_step": "select_venue",
    }


async def _verify_citations(state: AgentState) -> AgentState:
    from app.tools.citation.validate_citations import validate_citations

    cv = state["context_variables"]
    papers = cv.get("papers", [])

    report = {"verified_count": 0, "unverified_count": 0, "citations": []}
    if papers:
        try:
            latex_dir = os.path.join(state["workspace_path"], "writing_space", "latex")
            os.makedirs(latex_dir, exist_ok=True)
            from app.tools.latex_tool import generate_bib

            generate_bib(papers, latex_dir)
            bib_path = os.path.join(latex_dir, "references.bib")
            report = await validate_citations(bib_path)
        except Exception:
            pass

    return {
        **state,
        "context_variables": {**cv, "citation_report": report},
        "current_step": "verify_citations",
    }


async def _apply_venue_format(state: AgentState) -> AgentState:
    cv = state["context_variables"]
    venue = cv.get("venue", "arxiv")

    if venue == "arxiv":
        return {**state, "current_step": "apply_venue_format"}

    latex_dir = os.path.join(state["workspace_path"], "writing_space", "latex")
    main_tex = os.path.join(latex_dir, "main.tex")

    if not os.path.isfile(main_tex):
        return {**state, "current_step": "apply_venue_format"}

    try:
        venue_config = load_prompt("paper_writing", f"venue_style_{venue}")
        preamble = venue_config.get("user_template", "")
    except KeyError:
        preamble = ""

    if preamble:
        with open(main_tex) as f:
            content = f.read()
        content = re.sub(
            r"\\documentclass\{.*?\}.*?(?=\\begin\{document\})",
            preamble.strip(),
            content,
            flags=re.DOTALL,
        )
        with open(main_tex, "w") as f:
            f.write(content)

    return {**state, "current_step": "apply_venue_format"}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


async def run(state: AgentState) -> AgentState:  # noqa: C901
    try:
        state = await _load_inputs(state)
        state = await _select_venue(state)
        state = await _verify_citations(state)
        cv = state["context_variables"]

        state = await _write_section_node(
            state,
            "methodology",
            method_design_content=cv.get("method_design", "")[:3000],
            references_list=format_refs(cv.get("papers", [])),
        )
        cv = state["context_variables"]

        pm_related = query_paper_memory(state, "related work survey background")
        state = await _write_section_node(
            state,
            "related_work",
            project_topic=state["project_topic"],
            paper_memory_results=pm_related,
            survey_summary=cv.get("survey_summary", "")[:2000],
        )
        cv = state["context_variables"]

        state = await _write_section_node(
            state,
            "experiments",
            results_json=json.dumps(cv.get("results", {}))[:2000],
            figures_list=", ".join(cv.get("figures_list", [])),
            method_summary=cv.get("methodology_content", "")[:1000],
        )
        cv = state["context_variables"]

        state = await _write_section_node(
            state,
            "introduction",
            project_topic=state["project_topic"],
            method_summary=cv.get("methodology_content", "")[:1000],
            key_results=extract_key_results(cv.get("results", {})),
        )
        cv = state["context_variables"]

        state = await _write_section_node(
            state,
            "conclusion",
            method_summary=cv.get("methodology_content", "")[:1000],
            key_results=extract_key_results(cv.get("results", {})),
        )

        state = await _write_section_node(
            state,
            "abstract",
            paper_summary=_build_paper_summary(state),
        )

        state = await _assemble_latex(state)
        state = await _apply_venue_format(state)
        state = await _compile_pdf(state)

        cv = state["context_variables"]
        section_files = [
            "writing_space/latex/sections/methodology.tex",
            "writing_space/latex/sections/related_work.tex",
            "writing_space/latex/sections/experiments.tex",
            "writing_space/latex/sections/introduction.tex",
            "writing_space/latex/sections/conclusion.tex",
            "writing_space/latex/sections/abstract.tex",
        ]

        if cv.get("pdf_success"):
            abstract_file = os.path.join(state["workspace_path"], "writing_space", "latex", "sections", "abstract.tex")
            abstract_preview = ""
            if os.path.exists(abstract_file):
                with open(abstract_file) as f:
                    abstract_preview = f.read()[:300]
            section_list = "\n".join(f"- `{s}`" for s in section_files)
            lines = [
                "# Paper Generated\n\n",
                "**Status:** PDF compiled ✅\n\n",
                f"**Sections ({len(section_files)}):**\n{section_list}\n\n",
            ]
            if abstract_preview:
                lines.append(f"## Abstract Preview\n```\n{abstract_preview}\n```\n")
            summary = "".join(lines)
            if len(summary) > 3000:
                summary = summary[:3000]
            result = AgentResult(
                agent_name="paper_writing",
                status="success",
                output={
                    "summary": summary,
                    "latex_sections": section_files,
                    "pdf_path": "deliverables/paper.pdf",
                },
                files=section_files + ["deliverables/paper.pdf"],
                token_usage={},
            )
        else:
            compile_log = cv.get("compile_log", "No log available.")
            section_list = "\n".join(f"- `{s}`" for s in section_files)
            lines = [
                "# Paper Generated\n\n",
                "**Status:** PDF compilation failed ❌\n\n",
                f"**Sections ({len(section_files)}):**\n{section_list}\n\n",
                f"## Compilation Error\n{compile_log[:500]}\n",
            ]
            summary = "".join(lines)
            if len(summary) > 3000:
                summary = summary[:3000]
            result = AgentResult(
                agent_name="paper_writing",
                status="partial",
                output={
                    "summary": summary,
                    "latex_sections": section_files,
                },
                files=section_files,
                error=f"Compiler log (last 300 chars): {cv.get('compile_log', '')[-300:]}",
                token_usage={},
            )
        return {**state, "result": result.model_dump()}
    except Exception as exc:  # noqa: BLE001
        result = AgentResult(
            agent_name="paper_writing",
            status="failed",
            output={},
            error=f"Paper Writing failed: {exc}",
            token_usage={},
        )
        return {**state, "result": result.model_dump()}


# Register
from app.agents import registry  # noqa: E402

registry.register("paper_writing", run)
