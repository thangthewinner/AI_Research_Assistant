from __future__ import annotations
import asyncio
import pytest
from app.tools.execution.uv_executor import uv_run


@pytest.mark.asyncio
@pytest.mark.integration
async def test_simple_print(tmp_path):
    output = []
    async for line in uv_run('print("hello")', str(tmp_path)):
        output.append(line)
    assert any("hello" in line for line in output)


@pytest.mark.asyncio
async def test_timeout(tmp_path):
    output = []
    async for line in uv_run("import time; time.sleep(999)", str(tmp_path), timeout=1):
        output.append(line)
    assert any("[TIMEOUT" in line for line in output)


@pytest.mark.asyncio
async def test_cleanup_tempfile(tmp_path):
    async for _ in uv_run('print("test")', str(tmp_path)):
        pass
    assert not (tmp_path / ".tmp_script.py").exists()


@pytest.mark.asyncio
async def test_syntax_error_in_code(tmp_path):
    output = []
    async for line in uv_run("def f(:", str(tmp_path)):
        output.append(line)
    assert len(output) > 0


@pytest.mark.asyncio
async def test_imports_subprocess_but_blocks_execution(tmp_path):
    output = []
    async for line in uv_run(
        'import subprocess\nsubprocess.run(["echo", "hi"])',
        str(tmp_path),
    ):
        output.append(line)

    joined = "".join(output)
    assert "PermissionError: Subprocess execution denied (sandbox)" in joined
