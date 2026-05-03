from __future__ import annotations

from pathlib import Path


def test_dockerfiles_exist_and_have_base_images():
    root = Path(__file__).resolve().parents[1]
    docker_dir = root / "docker"

    gpu = docker_dir / "Dockerfile.ml"
    cpu = docker_dir / "Dockerfile.ml.cpu"

    assert gpu.exists()
    assert cpu.exists()

    gpu_text = gpu.read_text()
    cpu_text = cpu.read_text()

    assert "FROM nvidia/cuda" in gpu_text
    assert "WORKDIR /workspace" in gpu_text
    assert "ENTRYPOINT" in gpu_text

    assert "FROM python:3.11-slim" in cpu_text
    assert "WORKDIR /workspace" in cpu_text
    assert "ENTRYPOINT" in cpu_text


def test_docker_compose_exists_with_gpu_reservation():
    root = Path(__file__).resolve().parents[1]
    compose_file = root / "docker" / "docker-compose.yml"

    assert compose_file.exists()
    content = compose_file.read_text()
    assert "capabilities: [gpu]" in content
    assert "7860:7860" in content
