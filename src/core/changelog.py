"""src.core.changelog.py."""

from datetime import datetime, timedelta
from typing import Any

from src.core.model import StatusChange


def parse_status_history(data: dict[str, Any]) -> list[StatusChange]:
    """Parsing status history from Jira .json to StatusChange data model."""
    status_history = []
    for history in data["changelog"]["histories"]:
        for item in history["items"]:
            if item["field"] == "status":
                author = history.get("author", {}).get("displayName", "")
                changed_at = datetime.fromisoformat(history["created"].replace("Z", "+00:00"))
                from_status = item.get("fromString")
                to_status = item["toString"]
                status_history.append(
                    StatusChange(
                        author=author,
                        from_status=from_status,
                        to_status=to_status,
                        changed_at=changed_at,
                        time_spent=timedelta(0),
                    ),
                )
    status_history.sort(key=lambda x: x.changed_at)
    return status_history


def calc_status_time(status_history: list[StatusChange]) -> list[StatusChange]:
    """Calculating status time."""
    for i in range(len(status_history) - 1):
        current_change = status_history[i].changed_at
        next_change = status_history[i + 1].changed_at
        time_spent = next_change - current_change
        status_history[i].time_spent = time_spent
    return status_history
