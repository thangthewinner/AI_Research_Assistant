from __future__ import annotations

import asyncio
import json
import os
import re
from pathlib import Path

from app.agents.common._helpers import (
    llm_call,
    strip_code_fences,
    workspace_root,
)
from app.agents.common.contracts import AgentResult
from app.agents.common.prompts import format_prompt, load_prompt
from app.agents.runtime.state import AgentState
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
    from app.tools.search.unified_search import search_with_fallback
    from app.tools.search.github_tool import search_repos

    queries: list[str] = state["context_variables"].get("queries", [])
    all_papers: list[dict] = []
    all_gh: list[dict] = []

    async def _fetch(q: str) -> tuple[list[dict], list[dict]]:
        search_result = await search_with_fallback(q, limit=20)
        gh = await search_repos(q, 5)
        return search_result["papers"], gh

    results = await asyncio.gather(*[_fetch(q) for q in queries[:5]])
    for papers, gh in results:
        all_papers.extend(papers)
        all_gh.extend(gh)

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
    from app.tools.search.paper_reader_tool import (
        download_pdf,
        extract_text_from_pdf,
        split_into_chunks,
    )

    pm = get_paper_memory(state["workspace_path"])
    papers: list[dict] = state["context_variables"].get("raw_papers", [])
    pdf_dir = f"{state['workspace_path']}/pdfs"
    Path(pdf_dir).mkdir(parents=True, exist_ok=True)
    loop = asyncio.get_running_loop()

    paper_reading_results = []

    async def _read_paper(p: dict) -> dict | None:
        pdf_url = p.get("pdf_url")
        if not pdf_url:
            return None
        aid = p.get("arxiv_id") or (p.get("openalex_id", "") or "").split("/")[-1]
        pdf_path = os.path.join(pdf_dir, f"{aid[:20]}.pdf")
        ok = await download_pdf(pdf_url, pdf_path)
        if not ok:
            return None
        raw_text = await loop.run_in_executor(
            None, extract_text_from_pdf, pdf_path, 0
        )
        if not raw_text or len(raw_text) < 200:
            return None
        chunks = await loop.run_in_executor(
            None, split_into_chunks, raw_text, 4096
        )
        math_blocks = await _extract_math_llm(raw_text[:3000], state)
        return {
            "paper_id": aid,
            "title": p.get("title", ""),
            "pdf_path": pdf_path,
            "text": raw_text,
            "chunks": chunks,
            "math": math_blocks,
        }

    results = await asyncio.gather(*[_read_paper(p) for p in papers[:10]])
    for result in results:
        if result is None:
            continue
        paper_reading_results.append(result)
        content = f"{result['title']}\n{result['text'][:4000]}"
        paper_id = result["paper_id"]
        for i, chunk in enumerate(result.get("chunks", [])[:5]):
            chunk_id = f"{paper_id}_chunk_{i}"
            chunk_meta = {
                "title": result["title"],
                "paper_id": paper_id,
                "chunk_index": i,
                "has_math": bool(result.get("math")),
            }
            await loop.run_in_executor(
                None, pm.upsert, pm.COLLECTION, [chunk], [chunk_id], [chunk_meta]
            )

    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "paper_reading_results": paper_reading_results,
        },
        "current_step": "index_papers",
    }


async def _extract_math_llm(text: str, state: AgentState) -> list[str]:
    import json
    settings = get_settings()
    prompt = (
        "Extract all mathematical formulas, equations, and key notations from this paper text. "
        "Return a JSON list of strings, each being one formula in LaTeX or clear notation.\n\n"
        f"TEXT:\n{text[:5000]}\n\n"
        "Return format: {\"formulas\": [\"formula1\", \"formula2\", ...]}"
    )
    try:
        from app.agents.common._helpers import llm_call
        result = await llm_call(
            settings.llm_model_fast,
            "You are a math extraction assistant.",
            prompt,
            state=state,
        )
        data = json.loads(result)
        return data.get("formulas", [])
    except Exception:
        return []


PAPERS_SUFFICIENT_THRESHOLD = 10


def _filter_papers_by_concept(papers: list[dict], concept: str) -> list[dict]:
    concept_lower = concept.lower()
    concept_words = set(concept_lower.split())
    if not concept_words:
        return papers
    matched = []
    for p in papers:
        title = (p.get("title") or "").lower()
        abstract = (p.get("abstract") or "").lower()
        if concept_words & set(title.split()) or concept_words & set(abstract.split()):
            matched.append(p)
    return matched if matched else papers


async def _atomic_breakdown(state: AgentState) -> AgentState:
    settings = get_settings()
    prompt = load_prompt("deep_survey", "atomic_breakdown")
    p = format_prompt(prompt, topic=state["project_topic"], keywords=state["task_input"])
    raw = await llm_call(settings.llm_model_fast, p["system"], p["user"], state=state)
    raw = strip_code_fences(raw)
    concepts = _parse_json_block(raw, "atomic_concepts")
    if not concepts:
        concepts = [state["project_topic"]]
    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "atomic_concepts": concepts[:5],
        },
        "current_step": "atomic_breakdown",
    }


async def _synthesize(state: AgentState) -> AgentState:
    from app.agents.discovery import code_mapper, paper_reader

    settings = get_settings()
    concepts: list[str] = state["context_variables"].get("atomic_concepts", [state["project_topic"]])
    papers: list[dict] = state["context_variables"].get("deduped_papers", [])

    concept_results = []
    for concept in concepts[:5]:
        concept_papers = _filter_papers_by_concept(papers, concept)
        paper_urls = []
        for p in concept_papers[:3]:
            arxiv_id = p.get("arxiv_id")
            if arxiv_id:
                paper_urls.append(f"https://arxiv.org/abs/{arxiv_id}")
        sub_state = {
            **state,
            "task_input": "\n".join(paper_urls) if paper_urls else concept,
        }
        paper_result = await paper_reader.run(sub_state)
        code_result = await code_mapper.run(sub_state)
        paper_notes = paper_result.get("context_variables", {}).get("read_papers", [])
        code_summary = code_result.get("result", {}).get("output", {}).get("summary", "")
        concept_results.append({
            "concept": concept,
            "paper_notes": paper_notes,
            "code_summary": code_summary,
        })

    papers_list = "\n".join(
        f"- {p.get('title', '')} ({p.get('year', '')}) — {p.get('abstract', '')[:200]}"
        for p in papers[:30]
    )
    concept_context = "\n".join(
        f"Concept: {cr['concept']}\nCode: {cr.get('code_summary', '')}"
        for cr in concept_results
    )

    if len(papers) >= PAPERS_SUFFICIENT_THRESHOLD:
        prompt = load_prompt("deep_survey", "synthesize")
        p = format_prompt(prompt, papers_list=papers_list, memory_context=concept_context)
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
        p = format_prompt(prompt, papers_list=papers_list, memory_context=f"{concept_context}\n{memory_text}")
        survey = await llm_call(settings.llm_model_fast, p["system"], p["user"], state=state)

    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "survey_summary": survey,
            "concept_results": concept_results,
        },
        "current_step": "synthesize",
    }


async def _verify_citations(state: AgentState) -> AgentState:
    from app.tools.search.citation_verifier import verify_citation

    papers: list[dict] = state["context_variables"].get("deduped_papers", [])
    reading_results: list[dict] = state["context_variables"].get("paper_reading_results", [])
    reading_map = {r.get("paper_id"): r for r in reading_results}

    verified = []
    uncertain = []
    for p in papers:
        paper_id = p.get("arxiv_id") or (p.get("openalex_id") or "").split("/")[-1]
        text_sample = None
        if paper_id in reading_map:
            text_sample = reading_map[paper_id].get("text", "")
        result = verify_citation(p, p, text_sample)
        if result["verified"]:
            verified.append(p)
        else:
            uncertain.append({**p, "verification_issues": result["issues"]})

    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "verified_papers": verified,
            "uncertain_papers": uncertain,
        },
        "current_step": "verify_citations",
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
        state = await _verify_citations(state)
        try:
            state = await _atomic_breakdown(state)
        except Exception:
            state = {
                **state,
                "context_variables": {
                    **state["context_variables"],
                    "atomic_concepts": [state["project_topic"]],
                },
            }
        state = await _synthesize(state)
        state = await _write_files(state)

        cv = state["context_variables"]
        survey_summary = cv.get("survey_summary", "")
        deduped = cv.get("deduped_papers", [])
        top_papers = deduped[:5]
        verified = len([p for p in deduped if p.get("verified")])
        lines = [
            f"# Survey Results\n",
            f"**Papers Found:** {len(deduped)}  |  **Verified:** {verified}\n",
            f"\n## Key Findings\n{survey_summary[:2000]}\n",
            f"\n## Top Papers\n",
        ]
        for p in top_papers:
            title = p.get("title", "Unknown")
            arxiv = p.get("arxiv_id", "")
            lines.append(f"- **{title}**" + (f" (`{arxiv}`)" if arxiv else ""))
        summary = "".join(lines)
        if len(summary) > 3000:
            summary = summary[:3000]
        result = AgentResult(
            agent_name="deep_survey",
            status="success",
            output={
                "summary": summary,
            },
            files=[
                "search_results/papers.json",
                "search_results/survey_summary.md",
                "search_results/githubs.json",
            ],
        ).model_dump()
        return {**state, "result": result}
    except Exception as exc:  # noqa: BLE001
        result = AgentResult(
            agent_name="deep_survey",
            status="failed",
            output={},
            error=f"Deep survey failed: {exc}",
        ).model_dump()
        return {**state, "result": result}


# Intentional: register at import time so orchestrator registry can dispatch.
from app.agents import registry  # noqa: E402

registry.register("deep_survey", run)
