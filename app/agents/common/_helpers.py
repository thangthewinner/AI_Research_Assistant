from __future__ import annotations

import os
import re

import litellm
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from app.agents.runtime.state import AgentState, TokenUsage

try:
    from langdetect import detect as _langdetect_detect  # noqa: PLC2701
    _LANGDETECT_AVAILABLE = True
except ImportError:
    _langdetect_detect = None  # type: ignore[assignment]
    _LANGDETECT_AVAILABLE = False

MODEL_PRICES: dict[str, dict[str, float]] = {
    "openai/gpt-4o": {"prompt": 2.50 / 1_000_000, "completion": 10.00 / 1_000_000},
    "openai/gpt-4o-mini": {"prompt": 0.15 / 1_000_000, "completion": 0.60 / 1_000_000},
    "openai/gpt-4.1": {"prompt": 2.00 / 1_000_000, "completion": 8.00 / 1_000_000},
    "openai/gpt-4.1-mini": {"prompt": 0.40 / 1_000_000, "completion": 1.60 / 1_000_000},
    "openai/o3": {"prompt": 10.00 / 1_000_000, "completion": 40.00 / 1_000_000},
    "openai/o4-mini": {"prompt": 1.10 / 1_000_000, "completion": 4.40 / 1_000_000},
    "anthropic/claude-sonnet-4-20250514": {"prompt": 3.00 / 1_000_000, "completion": 15.00 / 1_000_000},
    "anthropic/claude-3-5-sonnet-20241022": {"prompt": 3.00 / 1_000_000, "completion": 15.00 / 1_000_000},
    "anthropic/claude-3-haiku-20240307": {"prompt": 0.25 / 1_000_000, "completion": 1.25 / 1_000_000},
}


def _estimate_cost(prompt_tokens: int, completion_tokens: int, model: str) -> float:
    prices = MODEL_PRICES.get(model) or MODEL_PRICES["openai/gpt-4o-mini"]
    return prompt_tokens * prices["prompt"] + completion_tokens * prices["completion"]


def workspace_root(workspace_path: str) -> str:
    return os.path.dirname(workspace_path)


def strip_code_fences(code: str) -> str:
    code = re.sub(r"^```(?:python)?\n?", "", code.strip())
    code = re.sub(r"\n?```$", "", code)
    return code.strip()


def format_refs(papers: list[dict]) -> str:
    return "\n".join(
        f"- [{p.get('arxiv_id', '?')}] {p.get('title', '')} ({p.get('year', '')})"
        for p in papers[:20]
    )


def extract_key_results(results: dict) -> str:
    steps = results.get("step_results", [])
    if not steps:
        return "No results available."
    success = sum(1 for s in steps if s.get("success"))
    lines = [f"{success}/{len(steps)} steps succeeded."]
    for s in steps:
        if s.get("success"):
            lines.append(f"- {s['step']}: {s['output'][:200]}")
    return "\n".join(lines)


RETRYABLE_EXCEPTIONS = (
    litellm.RateLimitError,
    litellm.APIConnectionError,
    litellm.Timeout,
    litellm.ServiceUnavailableError,
    litellm.InternalServerError,
)


def _retry_decorator():
    from app.core.config import get_settings
    s = get_settings()
    return retry(
        stop=stop_after_attempt(s.llm_retry_max_attempts),
        wait=wait_exponential(multiplier=s.llm_retry_backoff_base, max=s.llm_retry_backoff_max),
        retry=retry_if_exception_type(RETRYABLE_EXCEPTIONS),
        reraise=True,
    )


async def llm_call(model: str, system: str, user: str, messages: list[dict] | None = None, *, state: AgentState | None = None) -> str | None:
    from litellm import acompletion  # type: ignore[import-untyped]

    lang = None
    if state is not None:
        lang = state.get("context_variables", {}).get("detected_language")
    lang_instruction = f"\nRespond in the user's language ({lang})." if lang and lang != "en" else ""

    @_retry_decorator()
    async def _call():
        if messages is not None:
            _messages = [{"role": m["role"], "content": m["content"] + lang_instruction if m["role"] == "system" and lang_instruction else m["content"]} for m in messages]
        else:
            _messages = [
                {"role": "system", "content": system + lang_instruction},
                {"role": "user", "content": user},
            ]
        resp = await acompletion(
            model=model,
            messages=_messages,
        )

        if state is not None:
            usage = resp.usage
            prompt_tokens = usage.prompt_tokens if usage else 0
            completion_tokens = usage.completion_tokens if usage else 0
            cost = _estimate_cost(prompt_tokens, completion_tokens, model)
            entry: TokenUsage = {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "model": model,
                "cost_usd": round(cost, 6),
            }
            state.setdefault("token_log", []).append(entry)

        return resp.choices[0].message.content

    return await _call()


def query_paper_memory(state: AgentState, query: str, n: int = 8) -> str:
    """Query PaperMemory and return formatted context string."""
    from app.memory.memory_cache import get_paper_memory

    pm = get_paper_memory(state["workspace_path"])
    results = pm.query_paper(query, n_results=n)
    return "\n".join(r["doc"][:400] for r in results)


CONTEXT_TRUNCATION_LIMITS: dict[str, int] = {
    "raw_papers": 5,
    "survey_summary": 4000,
    "method_content": 3000,
    "hardware_summary": 500,
    "architecture": 3000,
    "algorithm": 3000,
    "gap_analysis": 3000,
    "experiment_steps": 20,
    "step_results": 5,
    "paper_text": 5000,
}

ESSENTIAL_KEYS = frozenset({
    "agent_run_uuid", "workspace_root", "queries", "executor_type",
    "dataset_path", "dataset_rel", "schema", "deduped_papers",
    "scored_ideas", "ideas", "figures_list", "impl_code", "impl_output",
    "impl_success", "pdf_success", "compile_log", "gate_uuid", "gate_pending",
})


def prune_context(cv: dict, max_chars: int = 8000) -> dict:
    """Trim context_variables to stay within approximate token budget.

    Keeps essential keys intact, truncates large text/blob fields to
    their configured limits, and slices list fields to keep only recent items.
    """
    pruned: dict = {}
    running_chars = 0

    for key, value in cv.items():
        if key in ESSENTIAL_KEYS or key == "fix_history":
            pruned[key] = value
            continue

        limit = CONTEXT_TRUNCATION_LIMITS.get(key)

        if isinstance(value, str):
            if limit is not None and running_chars + limit > max_chars:
                pruned[key] = value[:limit]
                running_chars += limit
            elif running_chars + len(value) > max_chars:
                pruned[key] = value[:max(max_chars - running_chars, 200)]
                running_chars += len(pruned[key])
            else:
                pruned[key] = value
                running_chars += len(value)
        elif isinstance(value, list):
            if limit is not None:
                pruned[key] = value[-limit:]
            else:
                pruned[key] = value[-5:]
            running_chars += sum(len(str(v)) for v in pruned[key][:3])
        elif isinstance(value, dict):
            pruned[key] = value
            running_chars += 200
        else:
            pruned[key] = value

    return pruned
