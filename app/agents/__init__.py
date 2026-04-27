from app.agents.state import AgentState, AgentResult
from app.agents.base import (
    case_resolved,
    case_partial,
    case_not_resolved,
    route_termination,
)
from app.agents.hitl_gate import HITLGateManager, GATE_MAP
from app.agents.orchestrator import run_agent, AGENT_NAMES
from app.agents import registry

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
from app.agents import (  # noqa: F401, E402
    ask_agent,
    plan_agent,
    deep_survey,
    idea_spark,
    method_design,
    auto_experiment,
    data_analysis,
    reproduce_paper,
    paper_writing,
    paper_reader,
    code_mapper,
)
