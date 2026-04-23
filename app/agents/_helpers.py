from __future__ import annotations

import os
import re

from app.agents.state import AgentState


def workspace_root(workspace_path: str) -> str:
    """Return workspace root (parent of project UUID dir)."""
    return os.path.dirname(os.path.dirname(workspace_path))


def strip_code_fences(code: str) -> str:
    """Remove ```python ... ``` wrappers from LLM output."""
    code = re.sub(r"^```(?:python)?\n?", "", code.strip())
    code = re.sub(r"\n?```$", "", code)
    return code.strip()


def format_refs(papers: list[dict]) -> str:
    """Format papers list as citation string for prompts."""
    return "\n".join(
        f"- [{p.get('arxiv_id', '?')}] {p.get('title', '')} ({p.get('year', '')})"
        for p in papers[:20]
    )


def extract_key_results(results: dict) -> str:
    """Extract summary string from results.json for prompts."""
    steps = results.get("step_results", [])
    if not steps:
        return "No results available."
    success = sum(1 for s in steps if s.get("success"))
    lines = [f"{success}/{len(steps)} steps succeeded."]
    for s in steps:
        if s.get("success"):
            lines.append(f"- {s['step']}: {s['output'][:200]}")
    return "\n".join(lines)


async def llm_call(model: str, system: str, user: str) -> str | None:
    """Async LiteLLM wrapper — never import openai/anthropic directly."""
    from litellm import acompletion  # type: ignore[import-untyped]

    resp = await acompletion(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    return resp.choices[0].message.content


def query_paper_memory(state: AgentState, query: str, n: int = 8) -> str:
    """Query PaperMemory and return formatted context string."""
    from app.memory.memory_cache import get_paper_memory

    pm = get_paper_memory(state["workspace_path"])
    results = pm.query_paper(query, n_results=n)
    return "\n".join(r["doc"][:400] for r in results)
