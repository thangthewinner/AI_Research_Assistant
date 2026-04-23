from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import get_settings, reload_settings_from_db
from app.ui.state_helpers import load_db_settings, save_settings_to_db

router = APIRouter()


class SettingsPayload(BaseModel):
    llm_model_heavy: str | None = None
    llm_model_fast: str | None = None
    llm_api_base: str | None = None
    code_exec_timeout: int | None = None
    docker_image: str | None = None
    latex_compiler: str | None = None


@router.get("/settings")
def read_settings() -> dict:
    s = get_settings()
    return {
        "llm_model_heavy": s.llm_model_heavy,
        "llm_model_fast": s.llm_model_fast,
        "workspace_root": s.workspace_root,
        "hitl_gates_enabled": s.hitl_gates_enabled,
        "code_exec_timeout": s.code_exec_timeout,
        "llm_api_base": s.llm_api_base,
        "docker_image": s.docker_image,
        "latex_compiler": s.latex_compiler,
    }


@router.post("/settings")
def update_settings(payload: SettingsPayload) -> dict:
    data = payload.model_dump(exclude_unset=True)
    timeout = data.get("code_exec_timeout")
    if timeout is not None:
        timeout = int(timeout)
    save_settings_to_db(
        heavy=data.get("llm_model_heavy", ""),
        fast=data.get("llm_model_fast", ""),
        openai_key="",
        anthropic_key="",
        api_base=data.get("llm_api_base", ""),
        exec_timeout=timeout or 30,
        docker_image=data.get("docker_image", ""),
        latex_compiler=data.get("latex_compiler", ""),
    )
    reload_settings_from_db()
    return {"updated": True, "fields": list(data.keys())}
