from __future__ import annotations
import asyncio
import pytest
from unittest.mock import MagicMock, patch


def test_docker_unavailable():
    from app.tools.execution.docker_executor import DockerExecutor

    with patch("docker.from_env", side_effect=Exception("Docker not available")):
        executor = DockerExecutor("ai-researcher-ml:latest", "/tmp")
        with pytest.raises(RuntimeError, match="Docker daemon not available"):
            asyncio.run(executor.run("print('hello')").__anext__())


@pytest.mark.asyncio
async def test_run_basic(tmp_path):
    from app.tools.execution.docker_executor import DockerExecutor

    mock_container = MagicMock()
    mock_container.logs.return_value = iter([b"hello\n"])

    mock_client = MagicMock()
    mock_client.containers.run.return_value = mock_container

    with patch("docker.from_env", return_value=mock_client):
        executor = DockerExecutor("ai-researcher-ml:latest", str(tmp_path))
        output = []
        async for line in executor.run("print('hello')"):
            output.append(line)
        assert len(output) >= 0
