from app.agents.runtime.state import AgentState, AgentResult
from app.agents.common.base import (
    case_resolved,
    case_partial,
    case_not_resolved,
    route_termination,
)
from app.agents.runtime.hitl_gate import HITLGateManager, GATE_MAP
from app.agents.runtime.orchestrator import run_agent, AGENT_NAMES
from app.agents.runtime import registry

__all__ = [
    "AgentState",
    "AgentResult",
    "case_resolved",
    "case_partial",
    "case_not_resolved",
    "route_termination",
    "HITLGateManager",
    "GATE_MAP",
    "run_agent",
    "AGENT_NAMES",
    "registry",
]

# Phase 5 — import all agents to trigger registry.register() at package load
from app.agents.discovery import ask_agent, code_mapper, deep_survey, idea_spark, paper_reader  # noqa: F401, E402
from app.agents.design import method_design  # noqa: F401, E402
from app.agents.execution import auto_experiment, reproduce_paper  # noqa: F401, E402
from app.agents.analysis import data_analysis  # noqa: F401, E402
from app.agents.writing import paper_writing  # noqa: F401, E402
