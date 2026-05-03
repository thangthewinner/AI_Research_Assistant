# Task 0: API Shapes Baseline

## AgentState (app/agents/state.py)
```python
class AgentState(TypedDict):
    project_uuid: str
    workspace_path: str
    project_topic: str
    hardware_info: dict
    task_input: str
    agent_name: str
    messages: list[dict]
    context_variables: dict[str, Any]
    current_step: str
    step_outputs: dict[str, str]
    result: AgentResult | None
    retry_count: int
    mode: Literal["ask", "plan", "execute"]
    token_log: list[TokenUsage]
```

## AgentResult (app/agents/state.py)
```python
class AgentResult(TypedDict):
    type: Literal["success", "partial", "failed"]
    summary: str
    output_files: list[str]
    failure_reason: str | None
    token_usage: list[TokenUsage] | None
```

## SSE Event Types (app/api/routers/chat.py)
- `project`: Emitted when a new project is created.
- `log`: Emitted for agent execution logs.
- `result`: Emitted for final agent results or errors.
- `pipeline`: Emitted for pipeline step updates.
- `cost`: Emitted for token usage/cost updates.

## Termination Helpers (app/agents/base.py)
- `case_resolved`: Sets result type to "success".
- `case_partial`: Sets result type to "partial".
- `case_not_resolved`: Sets result type to "failed".
