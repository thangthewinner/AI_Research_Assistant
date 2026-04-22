from __future__ import annotations
import asyncio
import os
from collections.abc import AsyncGenerator

OUTPUT_CAP = 50_000


async def uv_run(
    code: str,
    workspace_path: str,
    timeout: int = 300,
) -> AsyncGenerator[str, None]:
    """
    Write code to temp file, execute via `uv run`, stream stdout+stderr.

    Yields strings (lines). Yields [TIMEOUT] message on timeout.
    Total output capped at OUTPUT_CAP characters.
    """
    tmp_script = os.path.join(workspace_path, ".tmp_script.py")

    try:
        # Write code to temp file
        with open(tmp_script, "w") as f:
            f.write(code)

        # Run via uv
        proc = await asyncio.create_subprocess_exec(
            "uv",
            "run",
            tmp_script,
            cwd=workspace_path,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            preexec_fn=os.setsid,
        )

        # Stream output with timeout
        total_chars = 0
        try:
            async with asyncio.timeout(timeout):
                async for line_bytes in proc.stdout:
                    line = line_bytes.decode("utf-8", errors="replace")
                    if total_chars + len(line) > OUTPUT_CAP:
                        yield line[: OUTPUT_CAP - total_chars]
                        yield "\n[OUTPUT TRUNCATED]\n"
                        total_chars = OUTPUT_CAP
                        break
                    total_chars += len(line)
                    yield line
        except asyncio.TimeoutError:
            import signal
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except ProcessLookupError:
                pass
            yield f"\n[TIMEOUT: exceeded {timeout}s]\n"

        await proc.wait()

    finally:
        if os.path.exists(tmp_script):
            os.remove(tmp_script)
