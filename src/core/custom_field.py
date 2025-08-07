"""src.core.custom_field.py."""

import json
import logging
import re
from typing import Any, cast

logger = logging.getLogger(__name__)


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


def get_last_commit_update_offline(data: dict[str, Any]) -> str | None:  # noqa: C901
    """Getting last commit data from issue offline."""
    raw_value = data["custom_fields"].get("customfield_11200")

    if not raw_value:
        log_err = "Brak danych w customfield_11200"
        logger.error(log_err)
        return None

    json_start = raw_value.find("json={")
    if json_start == -1:
        json_error = "Nie znaleziono fragmentu 'json={' w customfield_11200"
        logger.error(json_error)
        return None

    json_start += len("json=")

    bracket_count = 0
    json_str = ""
    in_json = False

    for char in raw_value[json_start:]:
        if char == "{":
            bracket_count += 1
            in_json = True
        if in_json:
            json_str += char
        if char == "}":
            bracket_count -= 1
            if bracket_count == 0:
                break

    if not json_str:
        json_err_2 = "Nie udało się wyciągnąć treści JSON z customfield_11200"
        logger.error(json_err_2)
        return None

    try:
        parsed_json = json.loads(json_str)
        return cast("str | None", parsed_json["cachedValue"]["summary"]["repository"]["overall"]["lastUpdated"])
    except json.JSONDecodeError as e:
        decode_err = f"Błąd JSON decode: {e}"
        json_str_err = f"json_str: {json_str}"
        logger.exception(decode_err)
        logger.exception(json_str_err)
        return None
    except KeyError as e:
        key_err = f"Brakujący klucz: {e}"
        logger.exception(key_err)
        return None
