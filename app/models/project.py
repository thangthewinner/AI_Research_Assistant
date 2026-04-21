from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass
class Project:
    uuid: str
    name: str
    topic: str
    status: Literal["idle", "running", "error"]
    workspace_path: str
    created_at: str
    updated_at: str
