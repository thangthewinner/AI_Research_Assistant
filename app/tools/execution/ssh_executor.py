from __future__ import annotations
from collections.abc import AsyncGenerator


class SSHExecutor:
    """
    Execute code on remote GPU server via SSH. POST-MVP — interface only.
    Raises NotImplementedError when run() is called.
    """

    def __init__(self, host: str, user: str, key_path: str, remote_workspace: str):
        self.host = host
        self.user = user
        self.key_path = key_path
        self.remote_workspace = remote_workspace

    async def run(self, code: str, timeout: int = 3600) -> AsyncGenerator[str, None]:
        raise NotImplementedError("SSH executor is post-MVP. Use docker or uv.")

    async def download_results(self, local_workspace: str, patterns: list[str]) -> None:
        raise NotImplementedError("SSH executor is post-MVP.")
