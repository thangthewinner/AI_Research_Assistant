from __future__ import annotations

import asyncio
import json
import re

from app.agents._helpers import (
    llm_call,
    strip_code_fences,
    workspace_root,
)
from app.agents.base import case_not_resolved, case_resolved
from app.agents.prompts import format_prompt, load_prompt
from app.agents.state import AgentState
from app.core.config import get_settings


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _deduplicate(papers: list[dict]) -> list[dict]:
    """Remove duplicate papers by arXiv ID then by title prefix."""
    seen_ids: set[str] = set()
    seen_titles: set[str] = set()
    out: list[dict] = []
    for p in papers:
        aid = p.get("arxiv_id")
        title_key = p.get("title", "").lower().strip()[:60]
        if (aid and aid in seen_ids) or title_key in seen_titles:
            continue
        if aid:
            seen_ids.add(aid)
        seen_titles.add(title_key)
        out.append(p)
    return out


def _parse_json_block(raw: str, key: str) -> list:
    """Extract the value of *key* from the first JSON object in *raw*."""
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        try:
            return json.loads(match.group()).get(key, [])
        except (json.JSONDecodeError, AttributeError):
            pass
    return []


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------


async def _plan_search(state: AgentState) -> AgentState:
    settings = get_settings()
    prompt = load_prompt("deep_survey", "plan_search")
    p = format_prompt(
        prompt,
        topic=state["project_topic"],
        keywords=state["task_input"],
    )
    raw = await llm_call(settings.llm_model_fast, p["system"], p["user"], state=state)
    raw = strip_code_fences(raw)  # LLM may wrap JSON in ```json fences
    queries = _parse_json_block(raw, "queries")
    if not queries:
        queries = [state["project_topic"]]
    return {
        **state,
        "context_variables": {**state["context_variables"], "queries": queries},
        "current_step": "plan_search",
    }


async def _parallel_search(state: AgentState) -> AgentState:
    from app.tools.search.arxiv_tool import search_arxiv
    from app.tools.search.github_tool import search_repos
    from app.tools.search.semantic_scholar_tool import search_papers

    queries: list[str] = state["context_variables"].get("queries", [])
    all_arxiv: list[dict] = []
    all_ss: list[dict] = []
    all_gh: list[dict] = []

    loop = asyncio.get_running_loop()

    async def _fetch(q: str) -> tuple[list[dict], list[dict], list[dict]]:
        arxiv = await loop.run_in_executor(None, search_arxiv, q, 20)
        ss, gh = await asyncio.gather(search_papers(q, 20), search_repos(q, 5))
        return arxiv, ss, gh

    results = await asyncio.gather(*[_fetch(q) for q in queries[:5]])
    for arxiv, ss, gh in results:
        all_arxiv.extend(arxiv)
        all_ss.extend(ss)
        all_gh.extend(gh)

    # Normalise Semantic Scholar results to match arXiv schema
    for p in all_ss:
        p.setdefault("arxiv_id", None)
        p.setdefault("abstract", "")

    all_papers = all_arxiv + all_ss

    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "raw_papers": all_papers,
            "github_repos": all_gh,
        },
        "current_step": "parallel_search",
    }


async def _index_papers(state: AgentState) -> AgentState:
    from app.memory.memory_cache import get_paper_memory

    pm = get_paper_memory(state["workspace_path"])
    papers: list[dict] = state["context_variables"].get("raw_papers", [])
    loop = asyncio.get_running_loop()

    for p in papers:
        content = f"{p.get('title', '')}\n{p.get('abstract', '')}"
        paper_id = (
            p.get("arxiv_id")
            or p.get("paper_id")
            or p.get("title", "unknown")[:40].replace(" ", "_")
        )
        title = p.get("title", "")
        await loop.run_in_executor(None, pm.add_paper, content, paper_id, title)

    return {**state, "current_step": "index_papers"}


PAPERS_SUFFICIENT_THRESHOLD = 10


async def _synthesize(state: AgentState) -> AgentState:
    settings = get_settings()

    papers: list[dict] = state["context_variables"].get("deduped_papers", [])
    papers_list = "\n".join(
        f"- {p.get('title', '')} ({p.get('year', '')}) — {p.get('abstract', '')[:200]}"
        for p in papers[:30]
    )

    if len(papers) >= PAPERS_SUFFICIENT_THRESHOLD:
        prompt = load_prompt("deep_survey", "synthesize")
        p = format_prompt(prompt, papers_list=papers_list, memory_context="")
        survey = await llm_call(settings.llm_model_fast, p["system"], p["user"], state=state)
    else:
        from app.memory.memory_cache import get_paper_memory

        pm = get_paper_memory(state["workspace_path"])
        loop = asyncio.get_running_loop()
        memory_ctx = await loop.run_in_executor(
            None, pm.query_paper, state["project_topic"], 10
        )
        memory_text = "\n".join(r["doc"][:300] for r in memory_ctx)

        prompt = load_prompt("deep_survey", "synthesize")
        p = format_prompt(prompt, papers_list=papers_list, memory_context=memory_text)
        survey = await llm_call(settings.llm_model_fast, p["system"], p["user"], state=state)

    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "survey_summary": survey,
        },
        "current_step": "synthesize",
    }


async def _write_files(state: AgentState) -> AgentState:
    from app.tools.filesystem_tool import write_file

    cv = state["context_variables"]
    ws_root = workspace_root(state["workspace_path"])
    pid = state["project_uuid"]

    await write_file(
        pid,
        "search_results/papers.json",
        json.dumps(cv.get("deduped_papers", []), indent=2, ensure_ascii=False),
        ws_root,
    )
    await write_file(
        pid,
        "search_results/survey_summary.md",
        cv.get("survey_summary", ""),
        ws_root,
    )
    await write_file(
        pid,
        "search_results/githubs.json",
        json.dumps(cv.get("github_repos", []), indent=2, ensure_ascii=False),
        ws_root,
    )
    return {**state, "current_step": "write_files"}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


async def run(state: AgentState) -> AgentState:
    """Deep Survey agent — searches, indexes, and synthesises papers."""
    try:
        state = await _plan_search(state)
        state = await _parallel_search(state)
        state = await _index_papers(state)

        papers = _deduplicate(state["context_variables"].get("raw_papers", []))
        state = {
            **state,
            "context_variables": {
                **state["context_variables"],
                "deduped_papers": papers,
            },
        }

        state = await _synthesize(state)
        state = await _write_files(state)

        return case_resolved(
            state,
            f"Survey complete: {len(papers)} papers found and indexed.",
            [
                "search_results/papers.json",
                "search_results/survey_summary.md",
                "search_results/githubs.json",
            ],
        )
    except Exception as exc:  # noqa: BLE001
        return case_not_resolved(state, f"Deep survey failed: {exc}")


# Intentional: register at import time so orchestrator registry can dispatch.
from app.agents import registry  # noqa: E402

registry.register("deep_survey", run)
