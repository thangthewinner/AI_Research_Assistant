from __future__ import annotations
from app.core.database import get_db
import uuid as uuid_lib

GATE_MAP: dict[str, str] = {
    "deep_survey": "post_survey",
    "method_design": "post_method",
    "auto_experiment": "post_experiment",
}

VALID_AGENTS = frozenset(GATE_MAP.keys())
_GATE_COLUMNS = [
    "uuid",
    "project_uuid",
    "agent_run_uuid",
    "gate_name",
    "status",
    "feedback",
    "decided_at",
]


def _to_gate_dict(row) -> dict | None:
    if row is None:
        return None
    if isinstance(row, dict):
        return row
    if hasattr(row, "keys"):
        return {key: row[key] for key in row.keys()}
    if isinstance(row, tuple):
        return {
            column: row[index] if index < len(row) else None
            for index, column in enumerate(_GATE_COLUMNS)
        }
    return None


class HITLGateManager:
    def should_gate(self, agent_name: str, gates_enabled: bool) -> bool:
        """Return True when gating is enabled and the agent is in the gate map."""
        return gates_enabled and agent_name in VALID_AGENTS

    def create_gate(
        self, project_uuid: str, agent_run_uuid: str, agent_name: str
    ) -> str:
        """Insert pending gate record. Returns gate_uuid."""
        if agent_name not in GATE_MAP:
            raise ValueError(f"Unknown agent for gate: {agent_name}")

        gate_uuid = str(uuid_lib.uuid4())
        gate_name = GATE_MAP[agent_name]
        db = get_db()
        db.execute(
            "INSERT INTO hitl_gates (uuid, project_uuid, agent_run_uuid, gate_name, status) VALUES (?,?,?,?,?)",
            (gate_uuid, project_uuid, agent_run_uuid, gate_name, "pending"),
        )
        db.commit()
        return gate_uuid

    def approve(self, gate_uuid: str) -> None:
        """Set gate status='approved', record decided_at."""
        db = get_db()
        db.execute(
            "UPDATE hitl_gates SET status='approved', decided_at=datetime('now') WHERE uuid=?",
            (gate_uuid,),
        )
        db.commit()

    def reject(self, gate_uuid: str, feedback: str) -> None:
        """Set gate status='rejected', store feedback text."""
        db = get_db()
        db.execute(
            "UPDATE hitl_gates SET status='rejected', feedback=?, decided_at=datetime('now') WHERE uuid=?",
            (feedback, gate_uuid),
        )
        db.commit()

    def get_pending(self, project_uuid: str) -> list[dict]:
        """Return all pending gates for a project."""
        db = get_db()
        rows = db.execute(
            "SELECT * FROM hitl_gates WHERE project_uuid=? AND status='pending' ORDER BY rowid",
            (project_uuid,),
        ).fetchall()
        return [d for d in (_to_gate_dict(row) for row in rows) if d is not None]

    def get_gate(self, gate_uuid: str) -> dict | None:
        """Return single gate record by UUID. None if not found."""
        db = get_db()
        row = db.execute(
            "SELECT * FROM hitl_gates WHERE uuid=?", (gate_uuid,)
        ).fetchone()
        return _to_gate_dict(row)

    def get_project_gates(self, project_uuid: str) -> list[dict]:
        """Return ALL gates for a project (any status), sorted by created time."""
        db = get_db()
        rows = db.execute(
            "SELECT * FROM hitl_gates WHERE project_uuid=? ORDER BY rowid",
            (project_uuid,),
        ).fetchall()
        return [d for d in (_to_gate_dict(row) for row in rows) if d is not None]
