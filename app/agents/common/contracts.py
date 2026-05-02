from __future__ import annotations
from typing import Optional, Literal
from pydantic import BaseModel


class AgentResult(BaseModel):
    agent_name: str
    status: Literal["success", "partial", "failed"]
    output: dict
    references: list[dict] = []
    citations: list[dict] = []
    files: list[str] = []
    token_usage: dict = {}
    error: Optional[str] = None
    lessons: list[dict] = []


def validate_agent_result(result: AgentResult) -> bool:
    return True
