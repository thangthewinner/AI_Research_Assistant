from __future__ import annotations

from datetime import datetime, timezone
from dataclasses import dataclass


@dataclass
class Milestone:
    name: str
    proportion: float
    description: str


MILESTONES = [
    Milestone("Literature Survey", 0.10, "Complete deep survey, index papers"),
    Milestone("Ideation", 0.25, "Generate and score research ideas"),
    Milestone("Method Design", 0.40, "Design architecture and algorithm"),
    Milestone("Experimentation", 0.60, "Run experiments, collect results"),
    Milestone("Data Analysis", 0.75, "Analyze results, generate figures"),
    Milestone("Paper Writing", 0.90, "Write LaTeX sections, compile PDF"),
    Milestone("Final Review", 1.00, "Review and polish deliverables"),
]


def get_timeline_status(deadline: str | None) -> dict | None:
    """Calculate timeline status from a deadline ISO string.

    Returns None if no deadline set, otherwise:
    - days_remaining: float
    - recommended_milestone: str (current target)
    - progress_proportion: float (0.0-1.0)
    - urgency: 'low' | 'medium' | 'high' | 'critical'
    - milestones: list of milestone dicts with done/remaining
    """
    if not deadline:
        return None

    try:
        dl = datetime.fromisoformat(deadline)
        if dl.tzinfo is None:
            dl = dl.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
    except (ValueError, TypeError):
        return None

    delta = dl - now
    days_remaining = delta.total_seconds() / 86400

    if days_remaining <= 0:
        urgency = "critical"
        progress = 1.0
    elif days_remaining <= 1:
        urgency = "critical"
        progress = 0.95
    elif days_remaining <= 3:
        urgency = "high"
        progress = 0.85
    elif days_remaining <= 7:
        urgency = "medium"
        progress = 0.60
    else:
        urgency = "low"
        progress = 0.20

    current_milestone = None
    for m in MILESTONES:
        if progress <= m.proportion:
            current_milestone = m.name
            break
    if current_milestone is None:
        current_milestone = MILESTONES[-1].name

    return {
        "deadline": deadline,
        "days_remaining": round(days_remaining, 1),
        "urgency": urgency,
        "recommended_milestone": current_milestone,
        "progress_proportion": progress,
        "milestones": [
            {
                "name": m.name,
                "proportion": m.proportion,
                "description": m.description,
                "reached": progress >= m.proportion,
            }
            for m in MILESTONES
        ],
    }
