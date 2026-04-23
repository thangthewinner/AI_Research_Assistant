from __future__ import annotations

import asyncio

from app.agents._helpers import llm_call
from app.agents.base import case_not_resolved, case_partial
from app.agents.state import AgentState
from app.core.config import get_settings


_SYSTEM_PROMPT = """You are a research planning assistant.
Given the selected agent and the user's task, produce a concise step-by-step plan
of what the agent will do if executed.
Do NOT execute any code, write files, or perform searches.
Only describe the planned actions so the user can review and approve them.
"""


_AGENT_DESCRIPTIONS: dict[str, str] = {
    "deep_survey": "searches arXiv, Semantic Scholar, and GitHub; deduplicates and indexes papers; synthesizes a literature survey.",
    "idea_spark": "analyzes survey gaps, generates research ideas, and scores them for novelty against indexed papers.",
    "method_design": "designs architecture and algorithm from an idea proposal and writes method artifacts.",
    "auto_experiment": "plans experiment steps, generates and validates code, executes them (uv or Docker), and auto-fixes errors.",
    "data_analysis": "reads a dataset, plans EDA sections, generates analysis code, and writes a report with figures.",
    "reproduce_paper": "finds an arXiv paper, extracts its algorithm, implements it, validates, and runs the code.",
    "paper_writing": "loads prior artifacts, writes LaTeX sections (method, related work, experiments, etc.), and compiles a PDF.",
}


async def run(state: AgentState) -> AgentState:
    """Plan agent — generates a step-by-step plan for the selected agent without executing it."""
    try:
        settings = get_settings()
        agent_name = state["agent_name"]
        task = state["task_input"]
        topic = state.get("project_topic", "")
        desc = _AGENT_DESCRIPTIONS.get(agent_name, "performs its research task.")

        topic_line = f"Project topic: {topic}\n" if topic else ""
        user_prompt = (
            f"Selected agent: @{agent_name}\n"
            f"Agent description: {desc}\n"
            f"{topic_line}"
            f"User request: {task}\n\n"
            "Describe the exact steps this agent will take, including any files it will read or write, "
            "any code it will generate or execute, and any external searches it will perform."
        )

        plan = await asyncio.to_thread(
            llm_call,
            settings.llm_model_fast,
            _SYSTEM_PROMPT,
            user_prompt,
        )
        if plan is None:
            return case_not_resolved(state, "Plan agent failed: LLM returned empty response")
        return case_partial(
            state,
            f"📋 PLAN for @{agent_name}:\n\n{plan}",
            "Plan generated. Awaiting user confirmation to execute.",
            [],
        )
    except Exception as exc:  # noqa: BLE001
        return case_not_resolved(state, f"Plan agent failed: {exc}")


from app.agents import registry  # noqa: E402

registry.register("plan", run)
