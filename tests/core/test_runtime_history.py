from app.core.runtime_history import (
    create_run_record,
    list_project_run_events,
    list_session_run_events,
    persist_run_event,
)


def test_persist_run_event_round_trip(test_db, project_uuid):
    create_run_record(
        project_uuid=project_uuid,
        session_id="sess_1",
        run_id="run_1",
        trace_id="tr_1",
        agent_name="data_analysis",
        requested_agent="data_analysis",
        status="running",
    )
    persist_run_event(
        {
            "project_uuid": project_uuid,
            "session_id": "sess_1",
            "run_id": "run_1",
            "trace_id": "tr_1",
            "timestamp": "2026-05-03T10:00:00Z",
            "event_type": "agent.started",
            "agent_name": "data_analysis",
            "status": "running",
            "metadata": {"step_key": "start"},
        }
    )

    rows = list_project_run_events(project_uuid)
    assert len(rows) == 1
    assert rows[0]["run_id"] == "run_1"
    assert rows[0]["metadata"] == {"step_key": "start"}


def test_list_session_run_events_filters_to_requested_session(test_db, project_uuid):
    create_run_record(
        project_uuid=project_uuid,
        session_id="sess_a",
        run_id="run_a",
        trace_id="trace_a",
        agent_name="data_analysis",
        requested_agent="data_analysis",
        status="running",
    )
    create_run_record(
        project_uuid=project_uuid,
        session_id="sess_b",
        run_id="run_b",
        trace_id="trace_b",
        agent_name="deep_survey",
        requested_agent="deep_survey",
        status="running",
    )
    persist_run_event(
        {
            "project_uuid": project_uuid,
            "session_id": "sess_a",
            "run_id": "run_a",
            "trace_id": "trace_a",
            "timestamp": "2026-05-03T10:00:00Z",
            "event_type": "runtime.parse_intent",
            "agent_name": "data_analysis",
            "status": "running",
            "metadata": {"step_key": "parse_intent"},
        }
    )
    persist_run_event(
        {
            "project_uuid": project_uuid,
            "session_id": "sess_b",
            "run_id": "run_b",
            "trace_id": "trace_b",
            "timestamp": "2026-05-03T10:01:00Z",
            "event_type": "runtime.parse_intent",
            "agent_name": "deep_survey",
            "status": "running",
            "metadata": {"step_key": "parse_intent"},
        }
    )

    rows = list_session_run_events(project_uuid, "sess_a")
    assert [row["session_id"] for row in rows] == ["sess_a"]
    assert [row["run_id"] for row in rows] == ["run_a"]
