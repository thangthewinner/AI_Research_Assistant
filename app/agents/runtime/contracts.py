from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

RunStatus = Literal["success", "partial", "failed", "unsupported"]
ConfidenceLevel = Literal["high", "medium", "low"]
ArtifactStatus = Literal["ready", "partial", "failed"]


class ArtifactRecord(BaseModel):
    type: str
    path: str
    status: ArtifactStatus


class ArtifactManifest(BaseModel):
    run_id: str
    artifacts: list[ArtifactRecord]
    warnings: list[str] = Field(default_factory=list)
    stale: bool = False


class ResearchRequest(BaseModel):
    project_uuid: str
    session_id: str
    message_id: str
    requested_agent: str
    intent: str
    language: str = "en"
    preferred_output: list[str] = Field(default_factory=list)
    input_assets: list[dict[str, Any]] = Field(default_factory=list)
    constraints: dict[str, Any] = Field(default_factory=dict)
    history_refs: list[str] = Field(default_factory=list)


class RunResultRecord(BaseModel):
    run_id: str
    status: RunStatus
    summary: str
    artifacts: list[str] = Field(default_factory=list)
    error: str | None = None
    confidence: ConfidenceLevel = "medium"


class RunEventRecord(BaseModel):
    timestamp: str
    trace_id: str
    session_id: str
    run_id: str
    event_type: str
    agent_name: str
    status: str
    metadata: dict[str, Any] = Field(default_factory=dict)
