from app.agents.runtime.answer_composer import compose_final_answer


def test_compose_final_answer_appends_ready_artifacts():
    text = compose_final_answer(
        run_result={
            "status": "success",
            "output": {"summary": "Notebook generated with 4 plots."},
            "error": None,
        },
        artifact_manifest={
            "run_id": "run_1",
            "artifacts": [
                {"type": "notebook", "path": "notebook/eda.ipynb", "status": "ready"},
                {"type": "report", "path": "deliverables/eda_report.md", "status": "ready"},
            ],
            "warnings": [],
            "stale": False,
        },
    )
    assert "notebook/eda.ipynb" in text
    assert "deliverables/eda_report.md" in text


def test_compose_final_answer_avoids_duplicate_key_findings_block():
    text = compose_final_answer(
        run_result={
            "status": "success",
            "output": {
                "summary": "EDA complete.\n\nKey findings:\n- distributions: views mean=4.50",
                "key_findings": ["distributions: views mean=4.50"],
            },
            "error": None,
        },
        artifact_manifest={"run_id": "run_1", "artifacts": [], "warnings": [], "stale": False},
    )
    assert text.count("Key findings:") == 1
    assert text.count("distributions: views mean=4.50") == 1


def test_compose_final_answer_uses_vietnamese_labels():
    text = compose_final_answer(
        run_result={
            "status": "success",
            "output": {
                "summary": "Đã phân tích xong data.csv.",
                "key_findings": ["doanh thu tăng theo nhóm A"],
            },
            "error": None,
        },
        artifact_manifest={
            "run_id": "run_1",
            "artifacts": [
                {"type": "report", "path": "deliverables/eda_report.md", "status": "ready"},
            ],
            "warnings": [],
            "stale": False,
        },
        language="vi",
    )

    assert "Phát hiện chính:" in text
    assert "Tệp kết quả:" in text
    assert "Key findings:" not in text

def test_compose_final_answer_uses_error_for_failed_run():
    text = compose_final_answer(
        run_result={"status": "failed", "output": {"summary": ""}, "error": "Dataset preview failed: ImportError"},
        artifact_manifest={"run_id": "run_1", "artifacts": [], "warnings": [], "stale": False},
    )
    assert text == "Dataset preview failed: ImportError"
