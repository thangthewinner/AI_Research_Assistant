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
        """load_projects() returns list[list] (rows for gr.Dataframe)."""
        with patch("app.ui.state_helpers.get_db") as mock_db:
            cursor = MagicMock()
            cursor.fetchall.return_value = [
                {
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
            assert rows[0] == ["P1", "T1", "idle", "2024-01-01"]

    def test_empty_returns_empty_list(self):
        with patch("app.ui.state_helpers.get_db") as mock_db:
            cursor = MagicMock()
            cursor.fetchall.return_value = []
            conn = MagicMock()
            conn.execute.return_value = cursor
            mock_db.return_value = conn

            from app.ui.state_helpers import load_projects

            assert load_projects() == []


class TestCreateProject:
    def test_returns_pid_and_rows(self):
        with (
            patch("app.ui.state_helpers.get_db") as mock_db,
            patch("app.ui.state_helpers.create_workspace") as mock_ws,
            patch("app.ui.state_helpers.load_projects") as mock_lp,
        ):
            mock_ws.return_value = "/workspaces/test-uuid"
            mock_lp.return_value = [["MyProj", "Topic", "idle", "2024-01-01"]]
            conn = MagicMock()
            mock_db.return_value = conn

            from app.ui.state_helpers import create_project

            pid, rows = create_project("MyProj", "Topic")

            assert isinstance(pid, str) and len(pid) == 36  # UUID format
            assert rows == [["MyProj", "Topic", "idle", "2024-01-01"]]
            conn.execute.assert_called_once()
            conn.commit.assert_called_once()


class TestGetFileContent:
    def test_returns_content_and_language(self):
        with (
            patch("app.ui.state_helpers.get_settings") as mock_s,
            patch(
                "app.tools.filesystem_tool.read_file", new_callable=AsyncMock
            ) as mock_rf,
        ):
            mock_s.return_value.workspace_root = "/ws"
            mock_rf.return_value = "# Hello"
            from app.ui.state_helpers import get_file_content

            content, lang = get_file_content("notes/readme.md", "proj-uuid")
            assert content == "# Hello"
            assert lang == "markdown"

    def test_python_file_language(self):
        with (
            patch("app.ui.state_helpers.get_settings") as mock_s,
            patch(
                "app.tools.filesystem_tool.read_file", new_callable=AsyncMock
            ) as mock_rf,
        ):
            mock_s.return_value.workspace_root = "/ws"
            mock_rf.return_value = "print('hi')"
            from app.ui.state_helpers import get_file_content

            _, lang = get_file_content("code/main.py", "proj-uuid")
            assert lang == "python"

    def test_file_not_found(self):
        with (
            patch("app.ui.state_helpers.get_settings") as mock_s,
            patch(
                "app.tools.filesystem_tool.read_file", new_callable=AsyncMock
            ) as mock_rf,
        ):
            mock_s.return_value.workspace_root = "/ws"
            mock_rf.side_effect = FileNotFoundError("nope")
            from app.ui.state_helpers import get_file_content

            content, lang = get_file_content("missing.md", "proj-uuid")
            assert "not found" in content.lower()

    def test_path_traversal(self):
        with (
            patch("app.ui.state_helpers.get_settings") as mock_s,
            patch(
                "app.tools.filesystem_tool.read_file", new_callable=AsyncMock
            ) as mock_rf,
        ):
            mock_s.return_value.workspace_root = "/ws"
            mock_rf.side_effect = ValueError("path traversal")
            from app.ui.state_helpers import get_file_content

            content, _ = get_file_content("../../etc/passwd", "proj-uuid")
            assert "denied" in content.lower()


class TestIsImageFile:
    @pytest.mark.parametrize(
        "path,expected",
        [
            ("figure.png", True),
            ("chart.jpg", True),
            ("doc.md", False),
            ("code.py", False),
            ("photo.JPEG", True),
        ],
    )
    def test_extensions(self, path, expected):
        from app.ui.state_helpers import is_image_file

        assert is_image_file(path) == expected


# ---------------------------------------------------------------------------
# event_handlers tests
# ---------------------------------------------------------------------------


class TestHandleCreateProject:
    def test_creates_project_and_updates_session(self, session):
        with patch("app.ui.event_handlers.create_project") as mock_cp:
            mock_cp.return_value = ("uuid-123", [["P1", "T1", "idle", "2024-01-01"]])

            from app.ui.event_handlers import handle_create_project

            new_session, rows, msg = handle_create_project("P1", "T1", session)

            assert new_session["project_uuid"] == "uuid-123"
            assert new_session["project_name"] == "P1"
            assert "Created" in msg
            assert rows == [["P1", "T1", "idle", "2024-01-01"]]

    def test_empty_name_returns_warning(self, session):
        from app.ui.event_handlers import handle_create_project

        new_session, _, msg = handle_create_project("", "Topic", session)
        assert "required" in msg.lower()
        assert new_session["project_uuid"] is None  # session unchanged

    def test_empty_topic_returns_warning(self, session):
        from app.ui.event_handlers import handle_create_project

        _, _, msg = handle_create_project("Name", "", session)
        assert "required" in msg.lower()


class TestHandleRowSelect:
    def test_opens_project_and_updates_session(self, session):
        import pandas as pd

        table_data = pd.DataFrame(
            [["MyProject", "ML topic", "idle", "2024-01-01"]],
            columns=["Name", "Topic", "Status", "Created At"],
        )
        evt = MagicMock()
        evt.index = [0]

        with (
            patch("app.ui.event_handlers.get_project_by_name") as mock_gpn,
            patch("app.ui.event_handlers.load_message_history", return_value=[]),
        ):
            mock_gpn.return_value = {
                "uuid": "proj-uuid",
                "name": "MyProject",
                "topic": "ML topic",
            }
            from app.ui.event_handlers import handle_row_select

            new_session, msg, history = handle_row_select(evt, table_data, session)

        assert new_session["project_uuid"] == "proj-uuid"
        assert "Opened" in msg
        assert isinstance(history, list)

    def test_bad_index_returns_warning(self, session):
        evt = MagicMock()
        evt.index = []

        from app.ui.event_handlers import handle_row_select

        new_session, msg, history = handle_row_select(evt, None, session)
        assert "⚠" in msg
        assert history == []


class TestRefreshFileList:
    def test_no_project_returns_empty(self, session):
        from app.ui.event_handlers import refresh_file_list

        result = refresh_file_list(session)
        assert result["choices"] == []  # gr.update returns dict-like

    def test_with_project_returns_choices(self, session):
        session["project_uuid"] = "proj-123"
        with (
            patch("app.ui.event_handlers.list_workspace_files") as mock_ls,
            patch("app.ui.event_handlers.get_settings") as mock_s,
        ):
            mock_s.return_value.workspace_root = "/ws"
            mock_ls.return_value = [
                {"path": "search_results/papers.json"},
                {"path": "user_data/idea_proposal.md"},
            ]
            from app.ui.event_handlers import refresh_file_list

            result = refresh_file_list(session)

        assert "search_results/papers.json" in result["choices"]
        assert "user_data/idea_proposal.md" in result["choices"]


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
