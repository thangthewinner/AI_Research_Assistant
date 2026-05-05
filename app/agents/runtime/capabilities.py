from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal


CapabilityStatus = Literal["allowed", "unsupported"]


@dataclass(frozen=True)
class CapabilityDecision:
    status: CapabilityStatus
    reason: str = ""


_ALLOWED_DATA_ANALYSIS_EXTENSIONS = {".csv"}


def _attachment_extension(attachment: dict) -> str:
    candidate = str(attachment.get("path") or attachment.get("name") or "")
    return Path(candidate).suffix.lower()


def evaluate_agent_request(
    *,
    requested_agent: str,
    task_input: str,
    attachments: list[dict] | None = None,
) -> CapabilityDecision:
    normalized_agent = requested_agent.strip().lstrip("@").replace("-", "_")
    attachments = attachments or []

    if normalized_agent != "data_analysis" or not attachments:
        return CapabilityDecision(status="allowed")

    attachment_extensions = {_attachment_extension(attachment) for attachment in attachments}
    if ".csv" in attachment_extensions:
        return CapabilityDecision(status="allowed")

    if attachment_extensions == {".pdf"}:
        return CapabilityDecision(
            status="unsupported",
            reason="PDF input cannot be analyzed by data_analysis directly.",
        )

    return CapabilityDecision(
        status="unsupported",
        reason="data_analysis only supports CSV attachments directly.",
    )
