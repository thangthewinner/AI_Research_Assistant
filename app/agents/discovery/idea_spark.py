from __future__ import annotations

import json
import re

from app.agents.common._helpers import llm_call, workspace_root
from app.agents.common.contracts import AgentResult
from app.agents.common.prompts import format_prompt, load_prompt
from app.agents.runtime.state import AgentState
from app.core.config import get_settings


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _parse_json_array(raw: str) -> list[dict] | None:
    """Extract first JSON array from LLM output."""
    match = re.search(r"\[.*\]", raw, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group())
            if isinstance(data, list):
                return data
        except json.JSONDecodeError:
            pass
    return None


def _parse_ideas(raw: str) -> list[dict]:
    """Extract JSON array of idea dicts from LLM output."""
    data = _parse_json_array(raw)
    if data:
        return data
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

    references = cv.get("papers", [])
    if references and ideas:
        from app.tools.search.citation_verifier import verify_citation

        for idea in ideas:
            cited_titles = re.findall(r'"([^"]+)"', idea.get("novelty", "") + " " + idea.get("approach", ""))
            verified_refs = []
            for ct in cited_titles:
                for ref in references:
                    ref_title = ref.get("title", "")
                    if not ref_title:
                        continue
                    result = verify_citation({"title": ct}, ref)
                    if result["verified"]:
                        verified_refs.append(ref_title)
                        break
            idea["verified_references"] = verified_refs

    return {
        **state,
        "context_variables": {**state["context_variables"], "ideas": ideas},
        "current_step": "generate_ideas",
    }


async def _generate_competing_hypotheses(state: AgentState) -> AgentState:
    settings = get_settings()
    cv = state["context_variables"]
    ideas = cv.get("ideas", [])
    if not ideas:
        return {**state, "current_step": "generate_competing_hypotheses"}

    prompt = load_prompt("idea_spark", "competing_hypotheses")
    ideas_json = json.dumps([{"title": i.get("title", ""), "approach": i.get("approach", "")} for i in ideas], indent=2)
    p = format_prompt(
        prompt,
        topic=state["project_topic"],
        ideas=ideas_json,
    )
    raw = await llm_call(settings.llm_model_heavy, p["system"], p["user"], state=state)
    hypotheses_data = _parse_json_array(raw) or []

    hypotheses_by_title: dict[str, list[dict]] = {}
    for h in hypotheses_data:
        key = h.get("idea_title", "")
        hypotheses_by_title.setdefault(key, []).extend(h.get("hypotheses", []))

    enriched = []
    for idea in ideas:
        title = idea.get("title", "")
        enriched.append({
            **idea,
            "competing_hypotheses": hypotheses_by_title.get(title, []),
        })

    return {
        **state,
        "context_variables": {**cv, "ideas_with_hypotheses": enriched},
        "current_step": "generate_competing_hypotheses",
    }


async def _score_novelty(state: AgentState) -> AgentState:
    settings = get_settings()
    cv = state["context_variables"]
    ideas = cv.get("ideas_with_hypotheses", cv.get("ideas", []))
    if not ideas:
        return {**state, "current_step": "score_novelty"}

    prompt = load_prompt("idea_spark", "score_novelty")
    ideas_json = json.dumps(
        [
            {
                "title": i.get("title", ""),
                "approach": i.get("approach", ""),
                "novelty": i.get("novelty", ""),
                "hypotheses": i.get("competing_hypotheses", []),
            }
            for i in ideas
        ],
        indent=2,
    )
    p = format_prompt(
        prompt,
        topic=state["project_topic"],
        ideas_with_hypotheses=ideas_json,
    )
    raw = await llm_call(settings.llm_model_heavy, p["system"], p["user"], state=state)
    scores = _parse_json_array(raw) or []

    scores_by_title: dict[str, dict] = {}
    for s in scores:
        scores_by_title[s.get("title", "")] = s

    for idea in ideas:
        title = idea.get("title", "")
        score_info = scores_by_title.get(title, {})
        idea["llm_novelty"] = score_info.get("llm_novelty")
        idea["llm_feasibility"] = score_info.get("llm_feasibility")
        idea["evidence_quality"] = score_info.get("evidence_quality", "Very Low")
        idea["evidence_rationale"] = score_info.get("evidence_rationale", "")
        h_scores = score_info.get("hypotheses", [])
        existing_h = idea.get("competing_hypotheses", [])
        if h_scores and existing_h:
            h_map = {h.get("title", ""): h for h in h_scores}
            for h in existing_h:
                match = h_map.get(h.get("title", ""), {})
                h["llm_novelty"] = match.get("llm_novelty")
                h["llm_feasibility"] = match.get("llm_feasibility")
                h["evidence_quality"] = match.get("evidence_quality", "Very Low")

    return {
        **state,
        "context_variables": {**cv, "scored_ideas_with_hypotheses": ideas},
        "current_step": "score_novelty",
    }


async def _novelty_check(state: AgentState) -> AgentState:
    from app.memory.memory_cache import get_paper_memory
    from app.tools.novelty_checker import NoveltyChecker

    pm = get_paper_memory(state["workspace_path"])
    checker = NoveltyChecker(pm, pm._embed_fn)
    ideas: list[dict] = state["context_variables"].get("scored_ideas_with_hypotheses", state["context_variables"].get("ideas", []))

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

    lines = [f"# Research Idea Proposals\n\n**Topic:** {state['project_topic']}\n"]
    for i, idea in enumerate(scored_ideas, 1):
        lines.append(f"## Idea {i}: {idea.get('title', 'Untitled')}\n")
        lines.append(f"**Motivation:** {idea.get('motivation', '')}\n")
        lines.append(f"**Novelty Argument:** {idea.get('novelty', '')}\n")
        lines.append(f"**Approach:** {idea.get('approach', '')}\n")
        ln = idea.get("llm_novelty")
        lf = idea.get("llm_feasibility")
        eq = idea.get("evidence_quality", "")
        if ln is not None or lf is not None:
            lines.append(f"**Scores:** Novelty={ln}/10  Feasibility={lf}/10  Evidence={eq}\n")
        hyps = idea.get("competing_hypotheses", [])
        if hyps:
            lines.append("\n### Competing Hypotheses\n")
            for j, h in enumerate(hyps, 1):
                lines.append(f"**H{j}:** {h.get('title', '')}")
                lines.append(f"- Premise: {h.get('premise', '')}")
                lines.append(f"- Test: {h.get('test', '')}")
                hn = h.get("llm_novelty")
                hf = h.get("llm_feasibility")
                he = h.get("evidence_quality", "")
                if hn is not None or hf is not None:
                    lines.append(f"- Scores: Novelty={hn}/10  Feasibility={hf}/10  Evidence={he}")
                lines.append("")
    await write_file(pid, "user_data/idea_proposal.md", "\n".join(lines), ws_root)

    table_lines = [
        "# Novelty Analysis\n",
        "| # | Title | NB Score | LLM Novelty | Feasibility | Evidence |",
        "|---|-------|----------|-------------|-------------|---------|",
    ]
    for i, idea in enumerate(scored_ideas, 1):
        score = idea.get("novelty_score", "N/A")
        ln = idea.get("llm_novelty", "N/A")
        lf = idea.get("llm_feasibility", "N/A")
        eq = idea.get("evidence_quality", "N/A")
        table_lines.append(f"| {i} | {idea.get('title', 'Untitled')} | {score} | {ln} | {lf} | {eq} |")
    await write_file(
        pid,
        "user_data/novelty_analysis.md",
        "\n".join(table_lines),
        ws_root,
    )

    hyp_lines = ["# Competing Hypotheses\n"]
    for idea in scored_ideas:
        hyps = idea.get("competing_hypotheses", [])
        if hyps:
            hyp_lines.append(f"## {idea.get('title', 'Untitled')}\n")
            for j, h in enumerate(hyps, 1):
                hyp_lines.append(f"### H{j}: {h.get('title', '')}")
                hyp_lines.append(f"- **Premise:** {h.get('premise', '')}")
                hyp_lines.append(f"- **Test:** {h.get('test', '')}")
                hyp_lines.append(f"- **Evidence Quality:** {h.get('evidence_quality', 'N/A')}")
                hyp_lines.append("")
    if len(hyp_lines) > 1:
        await write_file(pid, "user_data/competing_hypotheses.md", "\n".join(hyp_lines), ws_root)

    return {**state, "current_step": "write_files"}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


async def run(state: AgentState) -> AgentState:
    """Idea Spark agent — generates research ideas, competing hypotheses, and novelty scores."""
    try:
        state = await _load_survey(state)
        state = await _analyze_gaps(state)
        state = await _generate_ideas(state)
        state = await _generate_competing_hypotheses(state)
        state = await _score_novelty(state)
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

        hypothesis_count = sum(
            len(i.get("competing_hypotheses", [])) for i in scored_ideas
        )
        # Build Markdown-formatted summary
        ideas_for_summary = scored_ideas or []
        if not ideas_for_summary:
            summary = "No research ideas were generated. Try refining your survey or topic."
        else:
            lines = [f"# Research Ideas ({len(ideas_for_summary)} ideas, {hypothesis_count} hypotheses)\n"]
            for i, idea in enumerate(ideas_for_summary, 1):
                title = idea.get("title") or "Untitled idea"
                lines.append(f"## Idea {i}: {title}")
                if idea.get("motivation"):
                    lines.append(f"**Motivation:** {idea['motivation']}")
                if idea.get("novelty"):
                    lines.append(f"**Novelty:** {idea['novelty']}")
                if idea.get("approach"):
                    lines.append(f"**Approach:** {idea['approach']}")
                ln = idea.get("llm_novelty")
                lf = idea.get("llm_feasibility")
                eq = idea.get("evidence_quality", "")
                if ln is not None or lf is not None:
                    lines.append(f"**Scores:** Novelty={ln}/10  |  Feasibility={lf}/10  |  Evidence={eq}")
                hyps = idea.get("competing_hypotheses", [])
                if hyps:
                    lines.append(f"\n### Competing Hypotheses ({len(hyps)})")
                    for j, h in enumerate(hyps, 1):
                        lines.append(f"**H{j}:** {h.get('title', 'Untitled')}")
                        if h.get("premise"):
                            lines.append(f"- {h['premise']}")
                lines.append("")
            summary = "\n".join(lines)
        # Truncate to 3000 chars if needed
        if len(summary) > 3000:
            summary = summary[:3000]
        result = AgentResult(
            agent_name="idea_spark",
            status="success",
            output={
                "summary": summary,
                "ideas": ideas,
                "scored_ideas": scored_ideas,
                "num_ideas": len(scored_ideas),
                "gap_analysis": cv.get("gap_analysis", ""),
                "competing_hypotheses": scored_ideas,
                "hypothesis_count": hypothesis_count,
            },
            references=references,
            files=[
                "user_data/idea_proposal.md",
                "user_data/novelty_analysis.md",
                "user_data/competing_hypotheses.md",
            ],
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
