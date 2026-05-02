from __future__ import annotations
from typing import Callable, Awaitable
from app.agents.runtime.state import AgentState

_registry: dict[str, Callable[[AgentState], Awaitable[AgentState]]] = {}


def register(name: str, fn: Callable[[AgentState], Awaitable[AgentState]]) -> None:
    _registry[name] = fn


def get(name: str) -> Callable[[AgentState], Awaitable[AgentState]]:
    if name not in _registry:
        raise KeyError(
            f"Agent '{name}' not registered. Available: {list(_registry.keys())}"
        )
    return _registry[name]


def list_agents() -> list[str]:
    return list(_registry.keys())
