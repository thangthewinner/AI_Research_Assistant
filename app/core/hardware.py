from __future__ import annotations

import platform
import shutil

import psutil


def get_hardware_info() -> dict:
    info = {
        "cpu": platform.processor() or platform.machine(),
        "cpu_cores": psutil.cpu_count(logical=True),
        "ram_gb": round(psutil.virtual_memory().total / 1e9, 1),
        "disk_free_gb": round(psutil.disk_usage("/").free / 1e9, 1),
        "gpu": [],
        "docker_available": shutil.which("docker") is not None,
        "latex_available": (
            shutil.which("pdflatex") is not None
            or shutil.which("xelatex") is not None
        ),
    }
    try:
        import torch
        if torch.cuda.is_available():
            info["gpu"] = [
                {
                    "name": torch.cuda.get_device_name(i),
                    "vram_gb": round(torch.cuda.get_device_properties(i).total_memory / 1e9, 1),
                }
                for i in range(torch.cuda.device_count())
            ]
    except ImportError:
        pass
    return info
