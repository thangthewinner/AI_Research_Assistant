from __future__ import annotations
import os
import yaml
from functools import lru_cache

PROMPTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "prompts")


@lru_cache(maxsize=32)
def load_prompt(agent_name: str, node_name: str) -> dict[str, str]:
    """Load prompt for a specific node from agent's YAML file."""
    yaml_path = os.path.join(PROMPTS_DIR, f"{agent_name}.yaml")
    with open(yaml_path) as f:
        data = yaml.safe_load(f)
    if node_name in data:
        return data[node_name]
    raise KeyError(f"Node '{node_name}' not found in {agent_name}.yaml")


def format_prompt(prompt: dict[str, str], **kwargs) -> dict[str, str]:
    """Apply .format(**kwargs) to user_template. Returns ready for LiteLLM messages."""
    return {
        "system": prompt["system"],
        "user": prompt["user_template"].format(**kwargs),
    }
