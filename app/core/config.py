from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # LLM
    llm_model_heavy: str = "openai/gpt-4o"
    llm_model_fast: str = "openai/gpt-4o-mini"
    llm_api_base: str = ""

    # API keys
    openai_api_key: str = ""
    anthropic_api_key: str = ""

    # Execution
    code_exec_timeout: int = 300
    docker_image: str = "ai-researcher-ml:latest"
    latex_compiler: str = "pdflatex"

    # Pipeline
    hitl_gates_enabled: bool = True

    # Retry
    llm_retry_max_attempts: int = 3
    llm_retry_backoff_base: float = 2.0
    llm_retry_backoff_max: float = 60.0

    # Workspace
    workspace_root: str = "./workspaces"
    log_level: str = "INFO"

    # SSH remote executor (post-MVP)
    ssh_host: str = ""
    ssh_user: str = ""
    ssh_key_path: str = ""
    ssh_remote_workspace: str = ""


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reload_settings_from_db() -> Settings:
    """Reload settings from DB into the singleton, merging over .env defaults."""
    global _settings
    from app.core.database import get_db

    db = get_db()
    rows = {
        r["key"]: r["value"]
        for r in db.execute("SELECT key, value FROM settings").fetchall()
    }
    db.close()

    if _settings is None:
        _settings = Settings()

    for key, value in rows.items():
        if hasattr(_settings, key):
            field_type = Settings.model_fields.get(key)
            if field_type is not None:
                if field_type.annotation is int:
                    setattr(_settings, key, int(value))
                elif field_type.annotation is bool:
                    setattr(_settings, key, value.lower() in ("true", "1", "yes"))
                else:
                    setattr(_settings, key, value)

    return _settings
