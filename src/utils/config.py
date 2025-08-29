"""src.utils.config.py."""

import os
from pathlib import Path
from typing import cast

import yaml
from dotenv import load_dotenv

from src.core.models import Config


def get_config() -> Config:
    """Returning auth info."""
    load_dotenv()
    return Config(
        email=os.getenv("EMAIL"),
        api_token=os.getenv("API_TOKEN"),
        jira_url=os.getenv("JIRA_URL"),
    )


def get_teams() -> list[str]:
    """Returning teams list."""
    config_path = Path(__file__).resolve().parents[2] / "config.yaml"
    with open(config_path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return cast(list[str], data.get("teams", []))
