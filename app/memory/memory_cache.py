from __future__ import annotations
from functools import lru_cache


@lru_cache(maxsize=32)
def get_paper_memory(workspace_path: str):
    from app.memory.paper_memory import PaperMemory
    return PaperMemory(workspace_path)


@lru_cache(maxsize=32)
def get_code_memory(workspace_path: str):
    from app.memory.code_memory import CodeMemory
    return CodeMemory(workspace_path)


@lru_cache(maxsize=32)
def get_research_memory(workspace_path: str):
    from app.memory.research_memory import ResearchMemory
    return ResearchMemory(workspace_path)


def invalidate_cache(workspace_path: str) -> None:
    get_paper_memory.cache_clear()
    get_code_memory.cache_clear()
    get_research_memory.cache_clear()