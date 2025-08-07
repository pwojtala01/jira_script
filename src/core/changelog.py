"""src.core.changelog.py."""

from datetime import datetime, timedelta
from typing import Any

from src.core.models import IssueData, StatusChange
from src.utils.time import parse_timedelta


def parse_status_history(data: dict[str, Any]) -> list[StatusChange]:
    """Parsing status history from Jira .json to StatusChange data model."""
    status_history = []
    histories = data.get("changelog", {}).get("histories", [])
    for history in histories:
        items = history.get("items", [])
        for item in items:
            if item["field"] == "status":
                author = history.get("author", {}).get("displayName", "Unknown")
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


def calc_status_time(status_history: list[StatusChange], created: datetime) -> list[StatusChange]:
    """Calculating status time."""
    for i in range(len(status_history)):
        if i == 0:
            current_change = created
            next_change = status_history[i].changed_at
        else:
            current_change = status_history[i - 1].changed_at
            next_change = status_history[i].changed_at
        time_spent = next_change - current_change
        status_history[i].time_spent = time_spent
    return status_history


def calc_full_task_time(status_history: list[StatusChange]) -> timedelta:
    """Calculating full task time."""
    full_time = timedelta(0)
    for s in status_history:
        full_time += s.time_spent
    return full_time


def convert_to_issue_data(raw_data: dict[str, Any]) -> IssueData:
    """Converting db result to IssueData model."""
    status_history = [
        StatusChange(
            author=s["author"],
            from_status=s.get("from_status"),
            to_status=s["to_status"],
            changed_at=s["changed_at"],
            time_spent=parse_timedelta(s["time_spent"]),
        )
        for s in raw_data.get("status_history", [])
    ]

    return IssueData(
        key=raw_data["key"],
        issue_id=raw_data["issue_id"],
        summary=raw_data["summary"],
        status_history=status_history,
        assignee=raw_data["assignee"],
        full_time=parse_timedelta(raw_data["full_time"]),
        custom_fields=raw_data["custom_fields"],
        created=raw_data["created"],
    )
