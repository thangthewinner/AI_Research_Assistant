from __future__ import annotations

import json
import os
from dataclasses import dataclass, asdict

from app.agents.common.lesson_store import Lesson


GLOBAL_LESSONS_DIR = os.path.expanduser("~/.ai-researcher")
GLOBAL_LESSONS_FILE = os.path.join(GLOBAL_LESSONS_DIR, "global_lessons.jsonl")


class GlobalLessonStore:
    """Cross-project lesson persistence. Lessons published here are visible to all projects."""

    def __init__(self, path: str = GLOBAL_LESSONS_FILE):
        self._path = path

    def publish(self, lessons: list[Lesson], project_topic: str = "") -> int:
        """Append lessons to the global store. Returns count published."""
        os.makedirs(os.path.dirname(self._path), exist_ok=True)
        count = 0
        with open(self._path, "a") as f:
            for lesson in lessons:
                entry = asdict(lesson)
                entry["project_topic"] = project_topic
                f.write(json.dumps(entry) + "\n")
                count += 1
        return count

    def subscribe(self, agent_name: str | None = None, topic_keywords: list[str] | None = None, limit: int = 5) -> list[dict]:
        """Retrieve relevant global lessons. Filter by agent name and/or topic keywords."""
        if not os.path.exists(self._path):
            return []

        results: list[dict] = []
        with open(self._path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue

                if agent_name and data.get("agent_name") != agent_name:
                    continue

                if topic_keywords:
                    topic = (data.get("project_topic", "") + " " + data.get("context", "")).lower()
                    if not any(kw.lower() in topic for kw in topic_keywords):
                        continue

                results.append(data)

        return results[-limit:]

    def stats(self) -> dict:
        """Return summary statistics of the global lesson store."""
        if not os.path.exists(self._path):
            return {"total": 0, "by_agent": {}}

        by_agent: dict[str, int] = {}
        total = 0
        with open(self._path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    agent = data.get("agent_name", "unknown")
                    by_agent[agent] = by_agent.get(agent, 0) + 1
                    total += 1
                except json.JSONDecodeError:
                    continue

        return {"total": total, "by_agent": by_agent}
