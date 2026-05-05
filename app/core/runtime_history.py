from __future__ import annotations

import json

from app.core.database import get_db


def create_runtime_session(project_uuid: str, session_id: str) -> None:
    db = get_db()
    db.execute(
        "INSERT OR IGNORE INTO runtime_sessions (project_uuid, session_id) VALUES (?, ?)",
        (project_uuid, session_id),
    )
    db.commit()
    db.close()


def create_run_record(
    *,
    project_uuid: str,
    session_id: str,
    run_id: str,
    trace_id: str,
    agent_name: str,
    requested_agent: str,
    status: str,
) -> None:
    create_runtime_session(project_uuid, session_id)
    db = get_db()
    db.execute(
        """
        INSERT INTO runtime_runs (
            project_uuid, session_id, run_id, trace_id, agent_name, requested_agent, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (project_uuid, session_id, run_id, trace_id, agent_name, requested_agent, status),
    )
    db.commit()
    db.close()


def update_run_record(run_id: str, *, agent_name: str | None = None, status: str, completed: bool = False) -> None:
    db = get_db()
    if completed:
        if agent_name is None:
            db.execute(
                "UPDATE runtime_runs SET status=?, completed_at=datetime('now') WHERE run_id=?",
                (status, run_id),
            )
        else:
            db.execute(
                "UPDATE runtime_runs SET agent_name=?, status=?, completed_at=datetime('now') WHERE run_id=?",
                (agent_name, status, run_id),
            )
    else:
        if agent_name is None:
            db.execute(
                "UPDATE runtime_runs SET status=? WHERE run_id=?",
                (status, run_id),
            )
        else:
            db.execute(
                "UPDATE runtime_runs SET agent_name=?, status=? WHERE run_id=?",
                (agent_name, status, run_id),
            )
    db.commit()
    db.close()


def persist_run_event(event: dict) -> None:
    db = get_db()
    db.execute(
        """
        INSERT INTO runtime_events (
            project_uuid, session_id, run_id, trace_id, timestamp,
            event_type, agent_name, status, metadata
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            event["project_uuid"],
            event["session_id"],
            event["run_id"],
            event["trace_id"],
            event["timestamp"],
            event["event_type"],
            event["agent_name"],
            event["status"],
            json.dumps(event.get("metadata", {})),
        ),
    )
    db.commit()
    db.close()


def list_project_run_events(project_uuid: str) -> list[dict]:
    db = get_db()
    rows = db.execute(
        "SELECT project_uuid, session_id, run_id, trace_id, timestamp, event_type, agent_name, status, metadata FROM runtime_events WHERE project_uuid=? ORDER BY timestamp ASC, id ASC",
        (project_uuid,),
    ).fetchall()
    db.close()
    return [
        {
            **row,
            "metadata": json.loads(row["metadata"] or "{}"),
        }
        for row in rows
    ]



def list_session_run_events(project_uuid: str, session_id: str) -> list[dict]:
    db = get_db()
    rows = db.execute(
        "SELECT project_uuid, session_id, run_id, trace_id, timestamp, event_type, agent_name, status, metadata FROM runtime_events WHERE project_uuid=? AND session_id=? ORDER BY timestamp ASC, id ASC",
        (project_uuid, session_id),
    ).fetchall()
    db.close()
    return [
        {
            **row,
            "metadata": json.loads(row["metadata"] or "{}"),
        }
        for row in rows
    ]


