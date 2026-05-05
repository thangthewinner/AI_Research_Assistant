from app.agents.runtime.contracts import (
    ArtifactManifest,
    ResearchRequest,
    RunEventRecord,
    RunResultRecord,
)


def test_run_result_supports_success_partial_failed_unsupported():
    statuses = ["success", "partial", "failed", "unsupported"]
    for status in statuses:
        record = RunResultRecord(
            run_id="run_1",
            status=status,
            summary="summary",
            artifacts=[],
            error=None if status in {"success", "partial"} else "error",
            confidence="medium",
        )
        assert record.status == status


def test_artifact_manifest_defaults():
    manifest = ArtifactManifest(run_id="run_1", artifacts=[])
    assert manifest.warnings == []
    assert manifest.stale is False


def test_research_request_keeps_normalized_assets():
    request = ResearchRequest(
        project_uuid="p1",
        session_id="sess_1",
        message_id="msg_1",
        requested_agent="data_analysis",
        intent="eda_deep_dive",
        language="vi",
        preferred_output=["notebook", "report"],
        input_assets=[{"type": "csv", "path": "user_data/data.csv"}],
        constraints={"grounded_only": True},
    )
    assert request.input_assets[0]["type"] == "csv"


def test_run_event_record_keeps_trace_session_run_ids():
    event = RunEventRecord(
        timestamp="2026-05-03T10:00:00Z",
        trace_id="tr_1",
        session_id="sess_1",
        run_id="run_1",
        event_type="agent.started",
        agent_name="data_analysis",
        status="running",
        metadata={"step_key": "start"},
    )
    assert event.trace_id == "tr_1"
