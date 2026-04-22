"""
Tests for Phase 6 — Gradio UI layer (state_helpers + event_handlers).

All external dependencies (database, filesystem, orchestrator) are mocked.
No Gradio server is started — functions are tested directly.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def session():
    """Return a fresh default session dict."""
    from app.ui.state_helpers import DEFAULT_SESSION

    return DEFAULT_SESSION.copy()


# ---------------------------------------------------------------------------
# state_helpers tests
# ---------------------------------------------------------------------------


class TestLoadProjects:
    def test_returns_list_of_lists(self):
        """load_projects() returns list[list] with uuid column first."""
        with patch("app.ui.state_helpers.get_db") as mock_db:
            cursor = MagicMock()
            cursor.fetchall.return_value = [
                {
                    "uuid": "proj-001",
                    "name": "P1",
                    "topic": "T1",
                    "status": "idle",
                    "created_at": "2024-01-01",
                },
            ]
            conn = MagicMock()
            conn.execute.return_value = cursor
            mock_db.return_value = conn

            from app.ui.state_helpers import load_projects

            rows = load_projects()
            assert isinstance(rows, list)
            assert rows[0][0] == "proj-001"
            assert rows[0][1] == "P1"

    def test_refresh_file_list_with_project(self, session):
        session["project_uuid"] = "proj-001"
        with patch("app.ui.event_handlers.list_workspace_files") as mock_ls:
            mock_ls.return_value = [
                {"path": "search_results/papers.json"},
            ]
            from app.ui.event_handlers import refresh_file_list

            result = refresh_file_list(session)

        assert "search_results/papers.json" in result["choices"]


class TestCheckHITLGate:
    def test_no_project_returns_hidden(self, session):
        from app.ui.event_handlers import check_hitl_gate

        visibility, msg = check_hitl_gate(session)
        assert visibility["visible"] is False
        assert msg == ""

    def test_no_pending_gates_returns_hidden(self, session):
        session["project_uuid"] = "proj-123"
        with patch("app.ui.event_handlers.HITLGateManager") as MockGM:
            MockGM.return_value.get_pending.return_value = []
            from app.ui.event_handlers import check_hitl_gate

            visibility, msg = check_hitl_gate(session)

        assert visibility["visible"] is False

    def test_pending_gate_returns_visible(self, session):
        session["project_uuid"] = "proj-123"
        with patch("app.ui.event_handlers.HITLGateManager") as MockGM:
            MockGM.return_value.get_pending.return_value = [
                {"uuid": "gate-uuid", "gate_name": "post_survey"}
            ]
            from app.ui.event_handlers import check_hitl_gate

            visibility, msg = check_hitl_gate(session)

        assert visibility["visible"] is True
        assert "Post Survey" in msg
        assert session["pending_gate_uuid"] == "gate-uuid"


class TestHandleApprove:
    def test_approves_gate_and_updates_chat(self, session):
        session["pending_gate_uuid"] = "gate-uuid"
        history = []
        with patch("app.ui.event_handlers.HITLGateManager") as MockGM:
            from app.ui.event_handlers import handle_approve

            new_session, new_history, visibility = handle_approve(session, history)

        MockGM.return_value.approve.assert_called_once_with("gate-uuid")
        assert (
            "pending_gate_uuid" not in new_session
            or new_session["pending_gate_uuid"] is None
        )
        assert any("approved" in str(m).lower() for m in new_history)
        assert visibility["visible"] is False

    def test_no_gate_is_safe(self, session):
        history = []
        from app.ui.event_handlers import handle_approve

        new_session, new_history, _ = handle_approve(session, history)
        assert len(new_history) == 0  # no message added


class TestHandleReject:
    def test_rejects_gate_and_updates_chat(self, session):
        session["pending_gate_uuid"] = "gate-uuid"
        history = []
        with patch("app.ui.event_handlers.HITLGateManager") as MockGM:
            from app.ui.event_handlers import handle_reject

            new_session, new_history, visibility = handle_reject(session, history)

        MockGM.return_value.reject.assert_called_once_with(
            "gate-uuid", feedback="Rejected via UI"
        )
        assert any("rejected" in str(m).lower() for m in new_history)
        assert visibility["visible"] is False
