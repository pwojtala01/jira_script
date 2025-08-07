"""src.utils.config.py."""

import os

from dotenv import load_dotenv

from src.core.models import Config


def get_config() -> Config:
    """Returning auth info."""
    load_dotenv()
    return Config(
        email=os.getenv("EMAIL"),
        api_token=os.getenv("API_TOKEN"),
        jira_url=os.getenv("JIRA_URL"),
        instance_id=os.getenv("INSTANCE_ID"),
        query_hash=os.getenv("QUERY_HASH"),
    )
