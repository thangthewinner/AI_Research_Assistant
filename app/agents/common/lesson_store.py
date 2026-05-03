from __future__ import annotations

import json
import os
from dataclasses import dataclass, asdict


@dataclass
class Lesson:
    agent_name: str
    error_type: str
    error_summary: str
    context: str
    timestamp: str  # ISO format


LESSONS_FILE = ".lessons.jsonl"


class LessonStore:
    """Persist and retrieve lessons from agent failures."""

    def __init__(self, workspace_path: str):
        self._path = os.path.join(workspace_path, LESSONS_FILE)

    def add(self, lesson: Lesson) -> None:
        os.makedirs(os.path.dirname(self._path), exist_ok=True)
        with open(self._path, "a") as f:
            f.write(json.dumps(asdict(lesson)) + "\n")

    def get_relevant(self, agent_name: str, limit: int = 3) -> list[Lesson]:
        if not os.path.exists(self._path):
            return []
        lessons: list[Lesson] = []
        with open(self._path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    lessons.append(Lesson(**data))
                except (json.JSONDecodeError, TypeError):
                    continue
        # Filter by agent, return most recent
        relevant = [l for l in lessons if l.agent_name == agent_name]
        return relevant[-limit:]

    def get_all(self, limit: int = 10) -> list[Lesson]:
        if not os.path.exists(self._path):
            return []
        lessons: list[Lesson] = []
        with open(self._path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    lessons.append(Lesson(**data))
                except (json.JSONDecodeError, TypeError):
                    continue
        return lessons[-limit:]


def format_lessons(lessons: list[Lesson]) -> str:
    if not lessons:
        return ""
    lines = ["Previous lessons from failures in this project:"]
    for l in lessons:
        lines.append(f"- [{l.agent_name}] {l.error_type}: {l.error_summary}")
    return "\n".join(lines)
