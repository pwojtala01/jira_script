"""src.core.custom_field.py."""

import re
from typing import Any


def custom_field_analyzer(field_to_analyze: str, task: dict[str, Any]) -> str:
    """Analyzing and returning result."""
    value = task.get("custom_fields", {}).get(field_to_analyze)

    if value is None:
        return "null"
    if isinstance(value, str) and value.strip() in {"", ".", "-", "_"}:
        return "fake"
    return "real"


def extract_client_and_title(summary: str) -> tuple[Any, str]:
    """Extracting client and title from summary."""
    match = re.match(r"\[(.*?)\]\s*(.*)", summary)
    if match:
        client = match.group(1)
        title = match.group(2)
        return client, title
    return None, summary
