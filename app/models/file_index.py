from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass
class FileIndex:
    uuid: str
    project_uuid: str
    file_path: str
    file_name: str
    file_type: str
    section: Literal["project_files", "deliverables", "figures"]
    size_bytes: int
    created_at: str
