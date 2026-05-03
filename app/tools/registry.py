from __future__ import annotations

from typing import Any

from app.tools.base import BaseTool, ToolResult


class ToolRegistry:
    """Central registry for tool lookup and execution."""

    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}
        self._schema_cache: list[dict[str, Any]] | None = None

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.name] = tool
        self._schema_cache = None

    def unregister(self, name: str) -> BaseTool | None:
        self._schema_cache = None
        return self._tools.pop(name, None)

    def get(self, name: str) -> BaseTool | None:
        return self._tools.get(name)

    def has(self, name: str) -> bool:
        return name in self._tools

    def list_tools(self) -> list[str]:
        return sorted(self._tools)

    def get_schemas(self) -> list[dict[str, Any]]:
        if self._schema_cache is None:
            self._schema_cache = [t.to_schema() for t in self._tools.values()]
        return self._schema_cache

    async def execute(self, name: str, **kwargs: Any) -> ToolResult:
        tool = self._tools.get(name)
        if tool is None:
            return ToolResult(success=False, error=f"Unknown tool: {name}")
        try:
            return await tool.execute(**kwargs)
        except Exception as e:
            return ToolResult(success=False, error=str(e))


_tool_registry = ToolRegistry()


def get_registry() -> ToolRegistry:
    return _tool_registry
