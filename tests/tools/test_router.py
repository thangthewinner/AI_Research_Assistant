from __future__ import annotations
import pytest
from app.tools.execution.router import route_executor


def test_route_plain_python():
    result = route_executor("x = 1", [], None)
    assert result == "uv"


def test_route_torch_in_code():
    result = route_executor("import torch; torch.nn.Module", [], None)
    assert result == "docker"


def test_route_torch_in_deps():
    result = route_executor("x = 1", ["torch"], None)
    assert result == "docker"


def test_route_ssh_priority():
    result = route_executor(
        "import torch; x = 1", [], {"host": "gpu.server", "user": "me"}
    )
    assert result == "ssh"


def test_route_ssh_no_ml():
    result = route_executor("x = 1", [], {"host": "gpu.server", "user": "me"})
    assert result == "uv"
