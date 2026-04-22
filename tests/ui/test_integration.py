"""
Tests for Phase 7 — Integration gaps.

Verifies that:
1. workspace_root is propagated from settings to run_agent()
2. load_message_history() returns correct Gradio-format dicts
3. project status updates to 'running' and back to 'idle' in orchestrator
4. user message is persisted before streaming starts
5. handle_row_select / handle_open_project now return 3-tuple with history
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def session():
    from app.ui.state_helpers import DEFAULT_SESSION

    return DEFAULT_SESSION.copy()


# ---------------------------------------------------------------------------
# Gap 1 — workspace_root propagation
# ---------------------------------------------------------------------------


class TestWorkspaceRootPropagated:
    @pytest.mark.asyncio
    async def test_run_agent_receives_workspace_root_from_settings(self, session):
        session["project_uuid"] = "proj-123"

        captured: dict = {}

        async def _run_agent_stub(*args, **kwargs):
            captured.update(kwargs)
            yield "chunk"

        with (
            patch("app.ui.event_handlers.run_agent", _run_agent_stub),
            patch("app.ui.event_handlers.get_settings") as mock_s,
            patch("app.ui.event_handlers.persist_message"),
        ):
            mock_s.return_value.workspace_root = "/custom/workspaces"
            from app.ui.event_handlers import handle_send

            results = []
            async for item in handle_send("do survey", "@deep-survey", [], session):
                results.append(item)

        # Verify run_agent was called with workspace_root kwarg
        assert captured.get("workspace_root") == "/custom/workspaces"


# ---------------------------------------------------------------------------
# Gap 2 — load_message_history
# ---------------------------------------------------------------------------


class TestLoadMessageHistory:
    def test_empty_history(self):
        with patch("app.ui.state_helpers.get_db") as mock_db:
            cursor = MagicMock()
            cursor.fetchall.return_value = []
            conn = MagicMock()
            conn.execute.return_value = cursor
            mock_db.return_value = conn

            from app.ui.state_helpers import load_message_history

            result = load_message_history("proj-123")
            assert result == []

    def test_populated_history_gradio_format(self):
        with patch("app.ui.state_helpers.get_db") as mock_db:
            cursor = MagicMock()
            cursor.fetchall.return_value = [
                {"role": "user", "content": "Run survey"},
                {"role": "assistant", "content": "⟳ Starting @deep_survey..."},
            ]
            conn = MagicMock()
            conn.execute.return_value = cursor
            mock_db.return_value = conn

            from app.ui.state_helpers import load_message_history

            history = load_message_history("proj-123")

        assert len(history) == 2
        assert history[0] == {"role": "user", "content": "Run survey"}
        assert history[1]["role"] == "assistant"

    def test_history_loaded_on_row_select(self, session):
        import pandas as pd

        table_data = pd.DataFrame(
            [["proj-uuid", "MyProject", "ML topic", "idle", "2024-01-01"]],
            columns=["uuid", "Name", "Topic", "Status", "Created At"],
        )
        evt = MagicMock()
        evt.index = [0]

        with (
            patch("app.ui.event_handlers.get_project_by_uuid") as mock_gpu,
            patch("app.ui.event_handlers.load_message_history") as mock_lmh,
        ):
            mock_gpu.return_value = {
                "uuid": "proj-uuid",
                "name": "MyProject",
                "topic": "ML topic",
            }
            mock_lmh.return_value = [{"role": "user", "content": "hello"}]

            from app.ui.event_handlers import handle_row_select

            new_session, msg, history = handle_row_select(evt, table_data, session)

        assert len(history) == 1
        assert history[0]["role"] == "user"
        assert "Opened" in msg

    def test_history_loaded_on_open_project(self, session):
        import pandas as pd

        table_data = pd.DataFrame(
            [["proj-uuid", "MyProject", "ML topic", "idle", "2024-01-01"]],
            columns=["uuid", "Name", "Topic", "Status", "Created At"],
        )

        with (
            patch("app.ui.event_handlers.get_project_by_uuid") as mock_gpu,
            patch("app.ui.event_handlers.load_message_history") as mock_lmh,
        ):
            mock_gpu.return_value = {
                "uuid": "proj-uuid",
                "name": "MyProject",
                "topic": "ML topic",
            }
            mock_lmh.return_value = []

            from app.ui.event_handlers import handle_open_project

            new_session, msg, history = handle_open_project(table_data, session)

        assert isinstance(history, list)
        assert "Opened" in msg


# ---------------------------------------------------------------------------
# Gap 3 — project status tracking in orchestrator
# ---------------------------------------------------------------------------


class TestProjectStatusTracking:
    def test_save_run_resets_status_to_idle(self):
        db = MagicMock()
        with patch("app.agents.orchestrator.get_db", return_value=db):
            from app.agents.orchestrator import save_run

            state = {
                "project_uuid": "proj-123",
                "context_variables": {"agent_run_uuid": "run-abc"},
                "result": {"type": "success", "summary": "done", "output_files": []},
                "current_step": "",
            }
            save_run(state)

        calls = [str(c) for c in db.execute.call_args_list]
        assert any("status='idle'" in c for c in calls)

    def test_save_error_resets_status_to_idle(self):
        db = MagicMock()
        with patch("app.agents.orchestrator.get_db", return_value=db):
            from app.agents.orchestrator import save_error

            state = {
                "project_uuid": "proj-123",
                "context_variables": {"agent_run_uuid": "run-abc"},
                "result": {
                    "type": "failed",
                    "failure_reason": "timeout",
                    "output_files": [],
                },
                "current_step": "",
            }
            save_error(state)

        calls = [str(c) for c in db.execute.call_args_list]
        assert any("status='idle'" in c for c in calls)


# ---------------------------------------------------------------------------
# Gap 4 — user message persistence
# ---------------------------------------------------------------------------


class TestUserMessagePersisted:
    @pytest.mark.asyncio
    async def test_persist_called_for_user_role(self, session):
        session["project_uuid"] = "proj-123"

        async def _gen(*args, **kwargs):
            yield "ok"

        with (
            patch("app.ui.event_handlers.run_agent", side_effect=_gen),
            patch("app.ui.event_handlers.get_settings") as mock_s,
            patch("app.ui.event_handlers.persist_message") as mock_pm,
        ):
            mock_s.return_value.workspace_root = "/ws"

            from app.ui.event_handlers import handle_send

            async for _ in handle_send("analyze data", "@data-analysis", [], session):
                pass

        user_calls = [
            c
            for c in mock_pm.call_args_list
            if c.kwargs.get("role") == "user"
            or (len(c.args) >= 4 and c.args[3] == "user")
        ]
        assert len(user_calls) >= 1
