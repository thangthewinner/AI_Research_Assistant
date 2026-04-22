from __future__ import annotations
import asyncio
import os
from collections.abc import AsyncGenerator


class DockerExecutor:
    """Run ML training code in isolated Docker container with GPU support."""

    def __init__(self, image: str, workspace_path: str, gpu: str | None = None):
        """
        Args:
            image: Docker image tag, e.g. "ai-researcher-ml:latest"
            workspace_path: Local path to mount as /workspace
            gpu: GPU device, e.g. "all", "device=0", None for CPU-only
        """
        self.image = image
        self.workspace_path = workspace_path
        self.gpu = gpu

    async def run(
        self,
        code: str,
        timeout: int = 3600,
    ) -> AsyncGenerator[str, None]:
        """
        Write code to temp file in workspace, run in container, stream logs.
        Container auto-removed on exit (--rm).
        Yields log lines. Yields [TIMEOUT] on timeout.
        """
        import docker
        from docker.types import DeviceRequest, Mount

        tmp_script = os.path.join(self.workspace_path, ".tmp_docker_script.py")

        try:
            # Write code to temp file
            with open(tmp_script, "w") as f:
                f.write(code)

            # Build container config
            device_requests = []
            if self.gpu:
                device_requests = [
                    DeviceRequest(device_ids=[self.gpu], capabilities=[["gpu"]])
                ]

            try:
                client = docker.from_env()
            except Exception as e:
                raise RuntimeError(f"Docker daemon not available: {e}")

            container = client.containers.run(
                self.image,
                f"python3 /workspace/.tmp_docker_script.py",
                volumes={
                    self.workspace_path: {
                        "bind": "/workspace",
                        "mode": "rw",
                    }
                },
                device_requests=device_requests,
                remove=True,
                stdout=True,
                stderr=True,
                stream=True,
            )

            # Stream logs with timeout
            total_chars = 0
            try:
                async with asyncio.timeout(timeout):
                    for line in container.logs(stream=True, follow=True):
                        if total_chars + len(line) > 50000:
                            yield line[: 50000 - total_chars]
                            yield "\n[OUTPUT TRUNCATED]\n"
                            total_chars = 50000
                            break
                        total_chars += len(line)
                        yield line
            except asyncio.TimeoutError:
                container.stop()
                yield f"\n[TIMEOUT: exceeded {timeout}s]\n"

        finally:
            if os.path.exists(tmp_script):
                os.remove(tmp_script)
