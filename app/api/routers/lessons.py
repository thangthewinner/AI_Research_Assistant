from __future__ import annotations

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.agents.common.global_lesson_store import GlobalLessonStore
from app.agents.common.lesson_store import Lesson, LessonStore

router = APIRouter()
_global_store = GlobalLessonStore()


class PublishLessonsPayload(BaseModel):
    project_uuid: str
    project_topic: str = ""
    lessons: list[dict]


class SubscribeQuery(BaseModel):
    agent_name: str | None = None
    topic_keywords: list[str] | None = None
    limit: int = 5


@router.post("/lessons/publish")
def publish_lessons(payload: PublishLessonsPayload) -> dict:
    lessons = [Lesson(**l) for l in payload.lessons]
    count = _global_store.publish(lessons, project_topic=payload.project_topic)
    return {"published": count, "project_uuid": payload.project_uuid}


@router.post("/lessons/subscribe")
def subscribe_lessons(payload: SubscribeQuery) -> dict:
    results = _global_store.subscribe(
        agent_name=payload.agent_name,
        topic_keywords=payload.topic_keywords,
        limit=payload.limit,
    )
    return {"lessons": results, "count": len(results)}


@router.get("/lessons/stats")
def global_lesson_stats() -> dict:
    return _global_store.stats()


@router.get("/projects/{project_uuid}/lessons/global")
def get_project_global_lessons(
    project_uuid: str,
    agent_name: str | None = Query(None),
    limit: int = Query(5),
) -> dict:
    from app.core.database import get_db

    db = get_db()
    row = db.execute("SELECT topic FROM projects WHERE uuid=?", (project_uuid,)).fetchone()
    db.close()

    topic_keywords = None
    if row and row.get("topic"):
        topic_keywords = row["topic"].lower().split()

    results = _global_store.subscribe(agent_name=agent_name, topic_keywords=topic_keywords, limit=limit)
    return {"lessons": results, "count": len(results)}
