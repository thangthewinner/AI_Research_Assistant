from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


@dataclass
class AgentRun:
    uuid: str
    project_uuid: str
    agent_name: str
    status: Literal["running", "completed", "partial", "failed", "timeout"]
    started_at: str
    message_uuid: str | None = None
    input_payload: dict = field(default_factory=dict)
    step_outputs: dict[str, str] = field(default_factory=dict)
    last_completed_step: str | None = None
    output_files: list[str] = field(default_factory=list)
    result_type: Literal["success", "partial", "failed"] | None = None
    error_message: str | None = None
    finished_at: str | None = None
