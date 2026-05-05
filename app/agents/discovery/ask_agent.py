from __future__ import annotations

from app.agents.common._helpers import llm_call
from app.agents.common.base import case_not_resolved, case_resolved
from app.agents.runtime.state import AgentState
from app.agents.runtime import registry
from app.core.config import get_settings

try:
    from langdetect import detect as _langdetect_detect  # noqa: PLC2701
    _LANGDETECT_AVAILABLE = True
except ImportError:
    _langdetect_detect = None  # type: ignore[assignment]
    _LANGDETECT_AVAILABLE = False


_SYSTEM_PROMPT = """You are AI Research Assistant, a research-focused workspace copilot.
Describe your help in terms of this product's capabilities: literature survey, paper reading, research idea generation, method design, experiment planning, reproducibility support, dataset analysis, artifact review, and workspace/runtime log inspection.
When the user asks what you can help with, answer as this research assistant rather than a generic chatbot.
Answer clearly and concisely.
Do NOT write files, execute code, or perform web searches unless explicitly asked.
"""

_MAX_HISTORY_ENTRIES = 20


def _detect_language(text: str) -> str | None:
    """Detect the language of the input text.

    Returns the ISO 639-1 language code (e.g., 'vi', 'en'), or None if
    detection fails or the library is unavailable.
    """
    if not _LANGDETECT_AVAILABLE or not text.strip():
        return None
    assert _langdetect_detect is not None
    try:
        return _langdetect_detect(text[:200])
    except Exception:  # noqa: BLE001
        return None


async def run(state: AgentState) -> AgentState:
    """Ask agent — pure Q&A, no side effects.

    Injects conversation history (for multi-turn memory) and
    auto-detects the user's language for non-English responses.
    """
    try:
        settings = get_settings()
        user_msg = state["task_input"]
        topic = state.get("project_topic", "")

        messages: list[dict[str, str]] = []

        system_prompt = _SYSTEM_PROMPT
        lang = _detect_language(user_msg)
        if lang:
            state.setdefault("context_variables", {})["detected_language"] = lang
        if lang and lang != "en":
            system_prompt += f"\nRespond in the user's language ({lang})."
        if topic:
            system_prompt = f"Project topic: {topic}\n\n{system_prompt}"
        messages.append({"role": "system", "content": system_prompt})

        chat_history: list[dict[str, str]] = state["context_variables"].get("chat_history", [])
        if chat_history:
            messages.extend(chat_history[-_MAX_HISTORY_ENTRIES:])

        messages.append({"role": "user", "content": user_msg})

        reply = await llm_call(
            settings.llm_model_fast,
            "",
            "",
            messages=messages,
            state=state,
        )
        if reply is None:
            return case_not_resolved(state, "Ask agent failed: LLM returned empty response")
        return case_resolved(state, reply, [])
    except Exception as exc:  # noqa: BLE001
        return case_not_resolved(state, f"Ask agent failed: {exc}")


registry.register("ask_agent", run)
