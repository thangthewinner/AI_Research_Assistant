from __future__ import annotations
import asyncio
import os
from collections.abc import AsyncGenerator

OUTPUT_CAP = 50_000

SANDBOX_PREAMBLE = """\
import builtins as _builtins
import os as _os
import subprocess as _subprocess

_original_open = _builtins.open
_original_import = _builtins.__import__

_ALLOWED_PREFIXES = {workspace_prefixes!r}


def _deny_subprocess(*args, **kwargs):
    raise PermissionError("Subprocess execution denied (sandbox)")


def _sandboxed_open(file, mode="r", *args, **kwargs):
    if isinstance(file, str):
        _resolved = _os.path.realpath(file)
        if not any(_resolved.startswith(p) or _resolved == p for p in _ALLOWED_PREFIXES):
            if any(m in str(mode) for m in ("w", "a", "x", "+")):
                raise PermissionError(f"Write access denied: {{file}} (sandbox)")
    return _original_open(file, mode, *args, **kwargs)


def _sandboxed_import(name, *args, **kwargs):
    _BLOCKED = {blocked_modules!r}
    _root = name.split(".")[0]
    if _root in _BLOCKED:
        raise ImportError(f"Import denied: {{name}} (sandbox)")
    return _original_import(name, *args, **kwargs)


_subprocess.Popen = _deny_subprocess
_subprocess.run = _deny_subprocess
_subprocess.call = _deny_subprocess
_subprocess.check_call = _deny_subprocess
_subprocess.check_output = _deny_subprocess
_subprocess.getoutput = _deny_subprocess
_subprocess.getstatusoutput = _deny_subprocess

_builtins.open = _sandboxed_open
_builtins.__import__ = _sandboxed_import
"""


def _build_sandbox_preamble(workspace_path: str) -> str:
    ws = os.path.realpath(workspace_path)
    prefixes = [ws]
    blocked = [
        "socket", "http", "requests",
        "ftplib", "smtplib", "telnetlib", "xmlrpc",
        "multiprocessing", "signal", "resource",
    ]
    return SANDBOX_PREAMBLE.format(
        workspace_prefixes=prefixes,
        blocked_modules=blocked,
    )


async def uv_run(
    code: str,
    workspace_path: str,
    timeout: int = 300,
    sandbox: bool = True,
) -> AsyncGenerator[str, None]:
    """
    Write code to temp file, execute via `uv run`, stream stdout+stderr.

    Yields strings (lines). Yields [TIMEOUT] message on timeout.
    Total output capped at OUTPUT_CAP characters.
    When sandbox=True, prepends a sandbox preamble that restricts
    filesystem writes to workspace_path and blocks dangerous imports.
    """
    tmp_script = os.path.join(workspace_path, ".tmp_script.py")

    try:
        if sandbox:
            preamble = _build_sandbox_preamble(workspace_path)
            full_code = preamble + "\n" + code
        else:
            full_code = code

        with open(tmp_script, "w") as f:
            f.write(full_code)

        proc = await asyncio.create_subprocess_exec(
            "uv",
            "run",
            tmp_script,
            cwd=workspace_path,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            preexec_fn=os.setsid if hasattr(os, "setsid") else None,
        )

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