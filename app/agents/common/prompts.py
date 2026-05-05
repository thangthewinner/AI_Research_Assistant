from __future__ import annotations
import os
import re
from functools import lru_cache
from typing import Any

import yaml

PROMPTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "prompts")
_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")


@lru_cache(maxsize=32)
def load_prompt(agent_name: str, node_name: str) -> dict[str, str]:
    """Load prompt for a specific node from agent's YAML file."""
    yaml_path = os.path.join(PROMPTS_DIR, f"{agent_name}.yaml")
    with open(yaml_path) as f:
        data = yaml.safe_load(f)
    if node_name in data:
        return data[node_name]
    raise KeyError(f"Node '{node_name}' not found in {agent_name}.yaml")


def _render_template(template: str, values: dict[str, Any]) -> str:
    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in values:
            return match.group(0)
        return str(values[key])

    return _PLACEHOLDER_RE.sub(replace, template)


def format_prompt(prompt: dict[str, str], **kwargs) -> dict[str, str]:
    """Apply placeholder rendering to system and user templates."""
    return {
        "system": _render_template(prompt["system"], kwargs),
        "user": _render_template(prompt["user_template"], kwargs),
    }
