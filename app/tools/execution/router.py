from __future__ import annotations
from typing import Literal

ML_INDICATORS = [
    "torch",
    "tensorflow",
    "jax",
    "keras",
    ".train()",
    "optimizer.step()",
    ".backward()",
    "cuda",
    "DataLoader",
    "nn.Module",
]


def route_executor(
    code: str,
    dependencies: list[str],
    ssh_config: dict | None = None,
) -> Literal["docker", "uv", "ssh"]:
    """
    Detect execution environment based on code content and dependencies.

    Priority:
      1. ML indicators detected + ssh_config set → "ssh"
      2. ML indicators detected → "docker"
      3. Otherwise → "uv"
    """
    combined = (code + " " + " ".join(dependencies)).lower()
    is_ml = any(ind.lower() in combined for ind in ML_INDICATORS)

    if is_ml and ssh_config is not None:
        return "ssh"
    elif is_ml:
        return "docker"
    else:
        return "uv"
