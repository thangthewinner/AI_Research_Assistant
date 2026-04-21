from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass
class Message:
    uuid: str
    project_uuid: str
    role: Literal["user", "assistant", "system"]
    content: str
    agent_name: str | None
    created_at: str
