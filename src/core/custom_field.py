"""src.core.custom_field.py."""

from typing import Any


def custom_field_analyzer(field_to_analyze: str, task: dict[str, Any]) -> str:
    """Analyzing and returning result."""
    value = task.get("custom_fields", {}).get(field_to_analyze)

    if value is None:
        return "null"
    if isinstance(value, str) and value.strip() in {"", ".", "-", "_"}:
        return "fake"
    return "real"
