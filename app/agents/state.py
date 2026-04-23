from __future__ import annotations
from typing import TypedDict, Literal, Any


class AgentResult(TypedDict):
    type: Literal["success", "partial", "failed"]
    summary: str
    output_files: list[str]
    failure_reason: str | None


class AgentState(TypedDict):
    project_uuid: str
    workspace_path: str
    project_topic: str
    hardware_info: dict
    task_input: str
    agent_name: str
    messages: list[dict]
    context_variables: dict[str, Any]
    current_step: str
    step_outputs: dict[str, str]
    result: AgentResult | None
    retry_count: int
    mode: Literal["ask", "plan", "execute"]
