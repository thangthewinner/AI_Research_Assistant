from __future__ import annotations

from typing import Any

from app.tools.base import BaseTool, ToolResult


class UvRunTool(BaseTool):
    """Unified tool wrapper for uv code execution."""

    @property
    def name(self) -> str:
        return "uv_run"

    @property
    def description(self) -> str:
        return "Execute Python code in a uv-managed virtual environment."

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "Python code to execute"},
                "workspace_path": {"type": "string", "description": "Path to project workspace"},
                "timeout": {"type": "integer", "description": "Timeout in seconds", "default": 300},
                "sandbox": {"type": "boolean", "description": "Run in sandbox mode", "default": True},
            },
            "required": ["code", "workspace_path"],
        }

    async def execute(self, **kwargs: Any) -> ToolResult:
        from app.tools.execution.uv_executor import uv_run

        code = kwargs["code"]
        workspace_path = kwargs["workspace_path"]
        timeout = kwargs.get("timeout", 300)
        sandbox = kwargs.get("sandbox", True)

        output_parts: list[str] = []
        try:
            async for chunk in uv_run(code, workspace_path, timeout=timeout, sandbox=sandbox):
                output_parts.append(chunk)
            return ToolResult(success=True, output="".join(output_parts))
        except Exception as e:
            return ToolResult(success=False, output="".join(output_parts), error=str(e))


class DockerRunTool(BaseTool):
    """Unified tool wrapper for Docker-based GPU/ML execution."""

    @property
    def name(self) -> str:
        return "docker_run"

    @property
    def description(self) -> str:
        return "Execute Python code in a Docker container with optional GPU support."

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "Python code to execute"},
                "workspace_path": {"type": "string", "description": "Path to project workspace"},
                "image": {"type": "string", "description": "Docker image name", "default": "ai-researcher-ml:latest"},
                "gpu": {"type": "string", "description": "GPU device identifier or None"},
                "timeout": {"type": "integer", "description": "Timeout in seconds", "default": 3600},
            },
            "required": ["code", "workspace_path"],
        }

    async def execute(self, **kwargs: Any) -> ToolResult:
        from app.tools.execution.docker_executor import DockerExecutor

        code = kwargs["code"]
        workspace_path = kwargs["workspace_path"]
        image = kwargs.get("image", "ai-researcher-ml:latest")
        gpu = kwargs.get("gpu")
        timeout = kwargs.get("timeout", 3600)

        executor = DockerExecutor(image=image, workspace_path=workspace_path, gpu=gpu)
        output_parts: list[str] = []
        try:
            async for chunk in executor.run(code, timeout=timeout):
                output_parts.append(chunk)
            return ToolResult(success=True, output="".join(output_parts))
        except Exception as e:
            return ToolResult(success=False, output="".join(output_parts), error=str(e))
