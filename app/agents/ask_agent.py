from __future__ import annotations

import asyncio

from app.agents._helpers import llm_call
from app.agents.base import case_not_resolved, case_resolved
from app.agents.state import AgentState
from app.core.config import get_settings


_SYSTEM_PROMPT = """You are a helpful AI research assistant.
Answer the user's question clearly and concisely.
Do NOT write files, execute code, or perform web searches unless explicitly asked.
If the user asks about a research topic, provide explanations, insights, and guidance.
"""


async def run(state: AgentState) -> AgentState:
    """Ask agent — pure Q&A, no side effects."""
    try:
        settings = get_settings()
        user_msg = state["task_input"]
        topic = state.get("project_topic", "")

        context = f"Project topic: {topic}\n\n" if topic else ""
        reply = await asyncio.to_thread(
            llm_call,
            settings.llm_model_fast,
            _SYSTEM_PROMPT,
            f"{context}{user_msg}",
        )
        if reply is None:
            return case_not_resolved(state, "Ask agent failed: LLM returned empty response")
        return case_resolved(state, reply, [])
    except Exception as exc:  # noqa: BLE001
        return case_not_resolved(state, f"Ask agent failed: {exc}")


from app.agents import registry  # noqa: E402

registry.register("ask", run)
