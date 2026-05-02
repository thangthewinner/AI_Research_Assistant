from __future__ import annotations

import asyncio
import json
import os
import re

from app.agents.common._helpers import llm_call, strip_code_fences, workspace_root
from app.agents.common.base import case_not_resolved, case_resolved
from app.agents.common.prompts import format_prompt, load_prompt
from app.agents.runtime.state import AgentState
from app.core.config import get_settings
from app.tools.filesystem_tool import write_file


def _parse_concepts(task_input: str, context_variables: dict) -> list[str]:
    concepts = context_variables.get("paper_concepts", [])
    if concepts:
        return concepts if isinstance(concepts, list) else [concepts]
    survey = context_variables.get("survey_summary", "")
    if survey:
        return [line.strip() for line in survey.split("\n") if line.strip()][:5]
    if task_input:
        return [task_input]
    return []


async def _search_repos_for_concept(
    concept: str, github_token: str | None = None
) -> dict:
    from app.tools.search.github_tool import search_github_code, search_repos

    repos, code_results = await asyncio.gather(
        search_repos(concept, limit=5, github_token=github_token),
        search_github_code(concept, limit=5, github_token=github_token),
    )
    return {"concept": concept, "repos": repos, "code_results": code_results}


async def _extract_code_notes(concept_results: list[dict]) -> list[dict]:
    settings = get_settings()
    notes = []
    for result in concept_results:
        concept = result["concept"]
        repos = result.get("repos", [])[:3]
        code_results = result.get("code_results", [])[:5]
        repos_text = "\n".join(
            f"- {r.get('repo', '?')}: {r.get('description', '')[:200]}"
            for r in repos
        )
        code_text = "\n".join(
            f"- {c.get('repo', '?')}/{c.get('path', '?')}"
            for c in code_results
        )
        try:
            prompt = load_prompt("code_mapper", "map_code")
            p = format_prompt(prompt, concept=concept, repos=repos_text, code_results=code_text)
            raw = await llm_call(settings.llm_model_fast, p["system"], p["user"])
            raw = strip_code_fences(raw)
            match = re.search(r"\{.*\}", raw, re.DOTALL)
            data = json.loads(match.group()) if match else {}
        except Exception:
            data = {}
        notes.append({
            "concept_id": re.sub(r"[^a-zA-Z0-9_-]", "_", concept.lower().replace(" ", "_"))[:50],
            "concept_name": concept,
            "repos_found": [{"name": r["repo"], "url": r["url"]} for r in repos if r.get("repo")],
            "implementations": data.get("implementations", []),
            "extracted_at": __import__("datetime").datetime.now().isoformat(),
        })
    return notes


async def _save_code_notes(state: AgentState, notes: list[dict]) -> list[str]:
    ws_root = workspace_root(state["workspace_path"])
    pid = state["project_uuid"]
    saved = []
    for note in notes:
        if note.get("concept_id"):
            rel_path = f"code_notes/{note['concept_id']}.json"
            await write_file(pid, rel_path, json.dumps(note, indent=2), ws_root)
            saved.append(rel_path)
    return saved


async def run(state: AgentState) -> AgentState:
    try:
        concepts = _parse_concepts(state["task_input"], state.get("context_variables", {}))
        if not concepts:
            return case_not_resolved(state, "No concepts found to map")
        github_token = os.environ.get("GITHUB_TOKEN")
        search_results = await asyncio.gather(
            *[_search_repos_for_concept(c, github_token) for c in concepts[:5]]
        )
        code_notes = await _extract_code_notes(search_results)
        saved_files = await _save_code_notes(state, code_notes)
        return case_resolved(
            state,
            f"Code mapper complete: {len(saved_files)} concepts mapped.",
            saved_files,
        )
    except Exception as exc:
        return case_not_resolved(state, f"Code mapper failed: {exc}")


from app.agents import registry
registry.register("code_mapper", run)
