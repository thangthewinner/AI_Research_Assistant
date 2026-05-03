from __future__ import annotations

import json
import os
import threading

from app.core.logging import StructuredLogger, log_event, log_interaction


def test_auto_creates_ds_dir(tmp_path):
    logger = StructuredLogger("test-proj", str(tmp_path))
    assert os.path.isdir(logger.ds_dir)
    assert logger.ds_dir.endswith(".ds")


def test_log_event_writes_valid_jsonl(tmp_path):
    logger = StructuredLogger("test-proj", str(tmp_path))
    logger.log_event(agent_name="deep_survey", step="parse_intent", event_type="step_complete", status="success")
    logger.log_event(agent_name="deep_survey", step="dispatch", event_type="step_complete", status="success")

    lines = open(logger._events_file).read().strip().split("\n")
    assert len(lines) == 2
    for line in lines:
        obj = json.loads(line)
        assert obj["timestamp"]
        assert obj["agent_name"] == "deep_survey"
        assert "event_type" in obj
        assert "status" in obj


def test_log_interaction_writes_valid_jsonl(tmp_path):
    logger = StructuredLogger("test-proj", str(tmp_path))
    logger.log_interaction(user_message="hello", agent_response="hi", approvals=["gate-1"])
    logger.log_interaction(user_message="run experiment", agent_response="done", corrections=["fix x"])

    lines = open(logger._interactions_file).read().strip().split("\n")
    assert len(lines) == 2
    for line in lines:
        obj = json.loads(line)
        assert obj["timestamp"]
        assert "user_message" in obj
        assert "agent_response" in obj


def test_concurrent_writes_dont_corrupt(tmp_path):
    logger = StructuredLogger("test-proj", str(tmp_path))
    n = 50
    errors = []

    def writer(idx: int):
        try:
            logger.log_event(agent_name="agent", step=f"step-{idx}", event_type="step_complete", status="success")
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=writer, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, f"Concurrent writes raised: {errors}"
    lines = open(logger._events_file).read().strip().split("\n")
    assert len(lines) == n
    for line in lines:
        json.loads(line)


def test_crash_recovery(tmp_path):
    logger = StructuredLogger("test-proj", str(tmp_path))
    logger.log_event(agent_name="agent", step="step-1", event_type="step_complete", status="success")
    logger.log_event(agent_name="agent", step="step-2", event_type="step_complete", status="success")

    with open(logger._events_file, "a") as f:
        f.write('{"timestamp": "partial')

    logger.log_event(agent_name="agent", step="step-3", event_type="step_complete", status="success")

    raw = open(logger._events_file).read()
    lines = [l for l in raw.strip().split("\n") if l]
    parsed = []
    for line in lines:
        try:
            parsed.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    assert len(parsed) >= 2
    assert parsed[0]["step"] == "step-1"
    assert parsed[1]["step"] == "step-2"


def test_helper_log_event(tmp_path):
    uid = "test-helper-event"
    log_event(uid, agent_name="survey", step="start", event_type="agent_start", status="running", workspace_root=str(tmp_path))
    log_event(uid, agent_name="survey", step="complete", event_type="agent_complete", status="success", workspace_root=str(tmp_path))

    lines = open(os.path.join(str(tmp_path), uid, ".ds", "events.jsonl")).read().strip().split("\n")
    assert len(lines) == 2


def test_helper_log_interaction(tmp_path):
    uid = "test-helper-interaction"
    log_interaction(uid, user_message="hello", agent_response="world", workspace_root=str(tmp_path))

    lines = open(os.path.join(str(tmp_path), uid, ".ds", "interaction_journal.jsonl")).read().strip().split("\n")
    assert len(lines) == 1


def test_separate_projects_have_separate_logs(tmp_path):
    logger_a = StructuredLogger("proj-a", str(tmp_path))
    logger_b = StructuredLogger("proj-b", str(tmp_path))
    logger_a.log_event(agent_name="a", step="s1", event_type="step_complete", status="success")
    logger_b.log_event(agent_name="b", step="s1", event_type="step_complete", status="success")

    lines_a = open(logger_a._events_file).read().strip().split("\n")
    lines_b = open(logger_b._events_file).read().strip().split("\n")
    assert len(lines_a) == 1
    assert len(lines_b) == 1
