from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone

DEFAULT_WORKSPACE_ROOT = "./workspaces"


class StructuredLogger:
    def __init__(self, project_uuid: str, workspace_root: str = DEFAULT_WORKSPACE_ROOT):
        self.project_uuid = project_uuid
        self.ds_dir = os.path.join(workspace_root, project_uuid, ".ds")
        self._events_file = os.path.join(self.ds_dir, "events.jsonl")
        self._interactions_file = os.path.join(self.ds_dir, "interaction_journal.jsonl")
        self._locks: dict[str, threading.Lock] = {}
        os.makedirs(self.ds_dir, exist_ok=True)

    def _lock_for(self, filepath: str) -> threading.Lock:
        if filepath not in self._locks:
            self._locks[filepath] = threading.Lock()
        return self._locks[filepath]

    def _write(self, filepath: str, data: dict) -> None:
        line = json.dumps(data, default=str) + "\n"
        with self._lock_for(filepath):
            with open(filepath, "a") as f:
                f.write(line)

    def log_event(
        self,
        agent_name: str = "",
        step: str = "",
        event_type: str = "",
        token_usage: dict | None = None,
        status: str = "",
        error: str = "",
    ) -> None:
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "agent_name": agent_name,
            "step": step,
            "event_type": event_type,
            "token_usage": token_usage or {},
            "status": status,
            "error": error,
        }
        self._write(self._events_file, event)

    def log_interaction(
        self,
        user_message: str = "",
        agent_response: str = "",
        corrections: list | None = None,
        approvals: list | None = None,
    ) -> None:
        interaction = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "user_message": user_message,
            "agent_response": agent_response,
            "corrections": corrections or [],
            "approvals": approvals or [],
        }
        self._write(self._interactions_file, interaction)


_loggers: dict[str, StructuredLogger] = {}
_loggers_lock = threading.Lock()


def _get_logger(project_uuid: str, workspace_root: str = DEFAULT_WORKSPACE_ROOT) -> StructuredLogger:
    global _loggers
    if project_uuid not in _loggers:
        with _loggers_lock:
            if project_uuid not in _loggers:
                _loggers[project_uuid] = StructuredLogger(project_uuid, workspace_root)
    return _loggers[project_uuid]


def log_event(
    project_uuid: str,
    agent_name: str = "",
    step: str = "",
    event_type: str = "",
    token_usage: dict | None = None,
    status: str = "",
    error: str = "",
    workspace_root: str = DEFAULT_WORKSPACE_ROOT,
) -> None:
    logger = _get_logger(project_uuid, workspace_root)
    logger.log_event(
        agent_name=agent_name,
        step=step,
        event_type=event_type,
        token_usage=token_usage,
        status=status,
        error=error,
    )


def log_interaction(
    project_uuid: str,
    user_message: str = "",
    agent_response: str = "",
    corrections: list | None = None,
    approvals: list | None = None,
    workspace_root: str = DEFAULT_WORKSPACE_ROOT,
) -> None:
    logger = _get_logger(project_uuid, workspace_root)
    logger.log_interaction(
        user_message=user_message,
        agent_response=agent_response,
        corrections=corrections,
        approvals=approvals,
    )
