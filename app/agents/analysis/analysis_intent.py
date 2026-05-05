from __future__ import annotations

from typing import Literal, TypedDict

AnalysisIntentKind = Literal[
    "summary",
    "deep_eda",
    "hypothesis_test",
    "regression",
    "classification",
    "relationship_analysis",
]


class AnalysisIntent(TypedDict):
    kind: AnalysisIntentKind
    reason: str


_DEEP_EDA_TOKENS = (
    "deepdive",
    "deep dive",
    "deep eda",
    "eda",
    "exploratory data analysis",
    "phân tích sâu",
    "phân tích kỹ",
)
_ANALYSIS_REQUEST_TOKENS = (
    *_DEEP_EDA_TOKENS,
    "analyze",
    "analysis",
    "summarize",
    "summary",
    "insight",
    "trend",
    "trends",
    "pattern",
    "patterns",
    "dataset",
    "data",
    "csv",
    "xlsx",
    "table",
    "bảng",
    "dữ liệu",
    "biến",
    "rating",
    "feature",
)
_REGRESSION_TOKENS = ("regression", "linear regression", "hồi quy")
_CLASSIFICATION_TOKENS = ("classification", "classify", "classifier", "phân loại")
_HYPOTHESIS_TOKENS = ("hypothesis", "t-test", "ttest", "anova", "kiểm định")
_RELATIONSHIP_TOKENS = (
    "correlation",
    "relationship",
    "associations",
    "mối quan hệ",
    "liên hệ",
)
_TABULAR_EXTENSIONS = (".csv", ".xlsx")


def _attachment_name(item: dict) -> str:
    return str(item.get("name", "")).lower()


def _history_text(chat_history: list[dict]) -> str:
    parts: list[str] = []
    for item in chat_history[-6:]:
        parts.append(str(item.get("content", "")).lower())
        for attachment in item.get("attachments", []) or []:
            parts.append(_attachment_name(attachment))
    return " ".join(part for part in parts if part)


def _has_tabular_attachments(items: list[dict]) -> bool:
    return any(_attachment_name(item).endswith(_TABULAR_EXTENSIONS) for item in items)


def _history_has_tabular_attachments(chat_history: list[dict]) -> bool:
    return any(
        _has_tabular_attachments((item.get("attachments", []) or []))
        for item in chat_history[-6:]
    )


def has_tabular_data_context(attachments: list[dict], chat_history: list[dict]) -> bool:
    return _has_tabular_attachments(attachments) or _history_has_tabular_attachments(chat_history)


def has_current_turn_analysis_intent(message: str, attachments: list[dict]) -> bool:
    message_text = message.lower()
    attachment_text = " ".join(_attachment_name(item) for item in attachments)
    text = " ".join(part for part in (message_text, attachment_text) if part)
    return any(token in text for token in _ANALYSIS_REQUEST_TOKENS) or any(
        token in text for token in _REGRESSION_TOKENS + _CLASSIFICATION_TOKENS + _HYPOTHESIS_TOKENS + _RELATIONSHIP_TOKENS
    )


def classify_analysis_intent(
    message: str,
    attachments: list[dict],
    chat_history: list[dict],
) -> AnalysisIntent:
    message_text = message.lower()
    history_text = _history_text(chat_history)
    attachment_text = " ".join(_attachment_name(item) for item in attachments)
    text = " ".join(part for part in (message_text, attachment_text, history_text) if part)
    has_data_context = has_tabular_data_context(attachments, chat_history)

    if any(token in text for token in _REGRESSION_TOKENS):
        return {"kind": "regression", "reason": "User requested regression analysis."}
    if any(token in text for token in _CLASSIFICATION_TOKENS):
        return {"kind": "classification", "reason": "User requested classification analysis."}
    if any(token in text for token in _HYPOTHESIS_TOKENS):
        return {"kind": "hypothesis_test", "reason": "User requested statistical hypothesis testing."}
    if any(token in text for token in _RELATIONSHIP_TOKENS):
        return {"kind": "relationship_analysis", "reason": "User requested relationship analysis."}
    if has_data_context and any(token in message_text for token in _DEEP_EDA_TOKENS):
        return {"kind": "deep_eda", "reason": "User requested deep exploratory data analysis."}
    if has_data_context and has_current_turn_analysis_intent(message, attachments):
        return {"kind": "deep_eda", "reason": "Current turn requests analysis on available tabular data context."}
    return {"kind": "summary", "reason": "No explicit current-turn analysis intent detected."}
