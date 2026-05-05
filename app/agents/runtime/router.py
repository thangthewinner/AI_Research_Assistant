from __future__ import annotations

from typing import Literal, TypeGuard, TypedDict

from app.agents.analysis.analysis_intent import classify_analysis_intent, has_tabular_data_context


class AutoRouteRoutingResult(TypedDict):
    kind: Literal["auto_route"]
    agent_name: None


class AgentRouteRoutingResult(TypedDict):
    kind: Literal["agent_route"]
    agent_name: str


RoutingResult = AutoRouteRoutingResult | AgentRouteRoutingResult


def auto_route() -> AutoRouteRoutingResult:
    return {"kind": "auto_route", "agent_name": None}


def agent_route(agent_name: str) -> AgentRouteRoutingResult:
    return {"kind": "agent_route", "agent_name": agent_name}


def is_auto_route(routing: RoutingResult) -> TypeGuard[AutoRouteRoutingResult]:
    return routing["kind"] == "auto_route"


def is_agent_route(routing: RoutingResult) -> TypeGuard[AgentRouteRoutingResult]:
    return routing["kind"] == "agent_route"


_RESEARCH_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("survey", "deep_survey"),
    ("literature", "deep_survey"),
    ("papers", "deep_survey"),
    ("idea", "idea_spark"),
    ("novel", "idea_spark"),
    ("method", "method_design"),
    ("architecture", "method_design"),
    ("experiment", "auto_experiment"),
    ("reproduce", "reproduce_paper"),
    ("dataset", "data_analysis"),
    ("csv", "data_analysis"),
    ("xlsx", "data_analysis"),
    ("analyze", "data_analysis"),
    ("latex", "paper_writing"),
    ("write paper", "paper_writing"),
)


def route_request(
    message: str,
    agent_name: str,
    attachments: list[dict] | None,
    chat_history: list[dict] | None = None,
) -> RoutingResult:
    normalized_agent = agent_name.strip().lstrip("@").replace("-", "_")
    if normalized_agent:
        return agent_route(normalized_agent)

    attachments = attachments or []
    chat_history = chat_history or []

    if has_tabular_data_context(attachments, chat_history):
        intent = classify_analysis_intent(message, attachments, chat_history)
        if intent["kind"] != "summary":
            return agent_route("data_analysis")

    text = message.lower()
    if attachments:
        attachment_names = " ".join(
            str(item.get("name", "")).lower() for item in attachments
        )
        text = f"{text} {attachment_names}".strip()

    for keyword, routed_agent in _RESEARCH_KEYWORDS:
        if keyword in text:
            return agent_route(routed_agent)

    return auto_route()

