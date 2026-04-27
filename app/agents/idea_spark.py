from __future__ import annotations

import json
import re

from app.agents._helpers import llm_call, workspace_root
from app.agents.contracts import AgentResult
from app.agents.prompts import format_prompt, load_prompt
from app.agents.state import AgentState
from app.core.config import get_settings


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _parse_ideas(raw: str) -> list[dict]:
    """Extract JSON array of idea dicts from LLM output."""
    match = re.search(r"\[.*\]", raw, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group())
            if isinstance(data, list) and data:
                return data
        except json.JSONDecodeError:
            pass
    return [{"title": "Untitled Idea", "motivation": raw[:300], "novelty": "", "approach": ""}]


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------


async def _load_survey(state: AgentState) -> AgentState:
    from app.tools.filesystem_tool import read_file

    ws_root = workspace_root(state["workspace_path"])
    pid = state["project_uuid"]

    try:
        papers_raw = await read_file(pid, "search_results/papers.json", ws_root)
        papers: list[dict] = json.loads(papers_raw)
    except (FileNotFoundError, json.JSONDecodeError):
        papers = []

    try:
        survey = await read_file(pid, "search_results/survey_summary.md", ws_root)
    except FileNotFoundError:
        survey = f"Topic: {state['project_topic']}"

    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "papers": papers,
            "survey_summary": survey,
        },
        "current_step": "load_survey",
    }


async def _analyze_gaps(state: AgentState) -> AgentState:
    settings = get_settings()
    prompt = load_prompt("idea_spark", "analyze_gaps")
    p = format_prompt(
        prompt,
        survey_summary=state["context_variables"].get("survey_summary", "")[:3000],
        memory_context="",
    )
    gap_analysis = await llm_call(settings.llm_model_heavy, p["system"], p["user"], state=state)
    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "gap_analysis": gap_analysis,
        },
        "current_step": "analyze_gaps",
    }


async def _generate_ideas(state: AgentState) -> AgentState:
    settings = get_settings()
    cv = state["context_variables"]
    prompt = load_prompt("idea_spark", "generate_ideas")
    p = format_prompt(
        prompt,
        topic=state["project_topic"],
        gap_analysis=cv.get("gap_analysis", "")[:2000],
    )
    raw = await llm_call(settings.llm_model_heavy, p["system"], p["user"], state=state)
    ideas = _parse_ideas(raw)
    return {
        **state,
        "context_variables": {**state["context_variables"], "ideas": ideas},
        "current_step": "generate_ideas",
    }


async def _novelty_check(state: AgentState) -> AgentState:
    from app.memory.memory_cache import get_paper_memory
    from app.tools.novelty_checker import NoveltyChecker

    pm = get_paper_memory(state["workspace_path"])
    checker = NoveltyChecker(pm, pm._embed_fn)
    ideas: list[dict] = state["context_variables"].get("ideas", [])

    scored: list[dict] = []
    for idea in ideas:
        try:
            result = await checker.check_novelty(
                idea.get("title", ""),
                idea.get("approach", ""),
            )
            scored.append(
                {
                    **idea,
                    "novelty_score": result["novelty_score"],
                    "assessment": result["assessment"],
                    "similar_papers": result["similar_papers"],
                }
            )
        except Exception:  # noqa: BLE001
            scored.append({**idea, "novelty_score": 1.0, "assessment": "unknown", "similar_papers": []})

    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "scored_ideas": scored,
        },
        "current_step": "novelty_check",
    }


async def _write_files(state: AgentState) -> AgentState:
    from app.tools.filesystem_tool import write_file

    cv = state["context_variables"]
    scored_ideas: list[dict] = cv.get("scored_ideas", cv.get("ideas", []))
    ws_root = workspace_root(state["workspace_path"])
    pid = state["project_uuid"]

    # idea_proposal.md — narrative
    lines = [f"# Research Idea Proposals\n\n**Topic:** {state['project_topic']}\n"]
    for i, idea in enumerate(scored_ideas, 1):
        lines.append(f"## Idea {i}: {idea.get('title', 'Untitled')}\n")
        lines.append(f"**Motivation:** {idea.get('motivation', '')}\n")
        lines.append(f"**Novelty Argument:** {idea.get('novelty', '')}\n")
        lines.append(f"**Approach:** {idea.get('approach', '')}\n")
    await write_file(pid, "user_data/idea_proposal.md", "\n".join(lines), ws_root)

    # novelty_analysis.md — score table
    table_lines = [
        "# Novelty Analysis\n",
        "| # | Title | Score | Assessment |",
        "|---|-------|-------|------------|",
    ]
    for i, idea in enumerate(scored_ideas, 1):
        score = idea.get("novelty_score", "N/A")
        assessment = idea.get("assessment", "N/A")
        table_lines.append(f"| {i} | {idea.get('title', 'Untitled')} | {score} | {assessment} |")
    await write_file(
        pid,
        "user_data/novelty_analysis.md",
        "\n".join(table_lines),
        ws_root,
    )
    return {**state, "current_step": "write_files"}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


async def run(state: AgentState) -> AgentState:
    """Idea Spark agent — generates research ideas and scores them for novelty."""
    try:
        state = await _load_survey(state)
        state = await _analyze_gaps(state)
        state = await _generate_ideas(state)
        state = await _novelty_check(state)
        state = await _write_files(state)
        cv = state["context_variables"]
        scored_ideas = cv.get("scored_ideas", [])
        ideas = cv.get("ideas", [])
        papers = cv.get("papers", [])

        references = []
        for p in papers:
            if isinstance(p, dict):
                references.append(
                    {
                        "title": p.get("title", ""),
                        "authors": p.get("authors", ""),
                    }
                )

        result = AgentResult(
            agent_name="idea_spark",
            status="success",
            output={
                "summary": f"Generated {len(scored_ideas)} research ideas with novelty scores.",
                "ideas": ideas,
                "scored_ideas": scored_ideas,
                "num_ideas": len(scored_ideas),
                "gap_analysis": cv.get("gap_analysis", ""),
            },
            references=references,
            files=["user_data/idea_proposal.md", "user_data/novelty_analysis.md"],
        ).model_dump()
        return {**state, "result": result}
    except Exception as exc:  # noqa: BLE001
        result = AgentResult(
            agent_name="idea_spark",
            status="failed",
            output={},
            error=f"Idea Spark failed: {exc}",
        ).model_dump()
        return {**state, "result": result}


# Register
from app.agents import registry  # noqa: E402

registry.register("idea_spark", run)
