from __future__ import annotations

from app.agents.analysis.analysis_intent import (
    classify_analysis_intent,
    has_current_turn_analysis_intent,
    has_tabular_data_context,
)


def test_classify_analysis_intent_detects_deep_eda_for_csv_bundle() -> None:
    intent = classify_analysis_intent(
        message="EDA deepdive dataset này",
        attachments=[
            {"name": "users.csv", "path": "user_data/users.csv"},
            {"name": "ratings.csv", "path": "user_data/ratings.csv"},
        ],
        chat_history=[],
    )

    assert intent["kind"] == "deep_eda"


def test_classify_analysis_intent_detects_regression_request() -> None:
    intent = classify_analysis_intent(
        message="chạy linear regression cho data này",
        attachments=[{"name": "train.csv", "path": "user_data/train.csv"}],
        chat_history=[],
    )

    assert intent["kind"] == "regression"


def test_classify_analysis_intent_detects_followup_on_prior_uploaded_data() -> None:
    intent = classify_analysis_intent(
        message="phân tích sâu hơn phần rating-price",
        attachments=[],
        chat_history=[
            {
                "role": "user",
                "content": "EDA data tôi vừa gửi lên",
                "attachments": [{"name": "items.csv", "path": "user_data/items.csv"}],
            }
        ],
    )

    assert intent["kind"] == "deep_eda"


def test_classify_analysis_intent_detects_relationship_analysis_followup() -> None:
    intent = classify_analysis_intent(
        message="phân tích mối quan hệ giữa rating và price",
        attachments=[],
        chat_history=[
            {
                "role": "user",
                "content": "EDA data tôi vừa gửi lên",
                "attachments": [{"name": "items.csv", "path": "user_data/items.csv"}],
            }
        ],
    )

    assert intent["kind"] == "relationship_analysis"


def test_classify_analysis_intent_does_not_reuse_old_csv_context_without_current_turn_analysis_cues() -> None:
    intent = classify_analysis_intent(
        message="What is overfitting?",
        attachments=[],
        chat_history=[
            {
                "role": "user",
                "content": "EDA data tôi vừa gửi lên",
                "attachments": [{"name": "items.csv", "path": "user_data/items.csv"}],
            }
        ],
    )

    assert intent["kind"] == "summary"


def test_has_current_turn_analysis_intent_requires_fresh_turn_cues() -> None:
    assert has_current_turn_analysis_intent("phân tích sâu hơn phần rating-price", [])
    assert not has_current_turn_analysis_intent("What is overfitting?", [])


def test_has_tabular_data_context_returns_false_without_tabular_attachments() -> None:
    assert not has_tabular_data_context(
        attachments=[{"name": "paper.pdf", "path": "user_data/paper.pdf"}],
        chat_history=[],
    )
