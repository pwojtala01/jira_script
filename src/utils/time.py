"""src.utils.time.py."""

import logging
import re
from datetime import UTC, date, datetime, timedelta

logger = logging.getLogger(__name__)

JSONLike = dict[str, "JSONLike"] | list["JSONLike"] | str | int | float | bool | None | datetime | timedelta | date


def parse_time_spent(time_str: str) -> timedelta:
    """Parsing time from str to timedelta."""
    if not time_str:
        return timedelta(0)

    days = hours = minutes = 0

    day_match = re.search(r"(\d+)\s*days?", time_str)
    hour_match = re.search(r"(\d+)\s*hours?", time_str)
    minute_match = re.search(r"(\d+)\s*minutes?", time_str)

    if day_match:
        days = int(day_match.group(1))
    if hour_match:
        hours = int(hour_match.group(1))
    if minute_match:
        minutes = int(minute_match.group(1))

    return timedelta(days=days, hours=hours, minutes=minutes)


def format_timedelta(td: timedelta) -> str:
    """Formatting time delta and returning as str."""
    days = td.days
    hours = td.seconds // 3600
    minutes = (td.seconds % 3600) // 60

    parts = []
    if days > 0:
        parts.append(f"{days} days")
    if hours > 0:
        parts.append(f"{hours} hours")
    if minutes > 0:
        parts.append(f"{minutes} minutes")

    return " ".join(parts) if parts else "less than minute"


def convert_dates(obj: JSONLike) -> JSONLike:
    """Recursively convert all datetime/date/timedelta objects to ISO string."""
    if isinstance(obj, dict):
        return {k: convert_dates(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [convert_dates(v) for v in obj]
    if isinstance(obj, datetime | date):
        return obj.isoformat()
    if isinstance(obj, timedelta):
        return format_timedelta(obj)
    return obj


def parse_timedelta(value: timedelta | str) -> timedelta:
    """Parsing time from str to timedelta."""
    if isinstance(value, timedelta):
        return value
    if value == "instant":
        return timedelta(0)
    if isinstance(value, str):
        days = hours = minutes = 0
        day_match = re.search(r"(\d+)\s*days?", value)
        hour_match = re.search(r"(\d+)\s*hours?", value)
        minute_match = re.search(r"(\d+)\s*minutes?", value)
        if day_match:
            days = int(day_match.group(1))
        if hour_match:
            hours = int(hour_match.group(1))
        if minute_match:
            minutes = int(minute_match.group(1))
        return timedelta(days=days, hours=hours, minutes=minutes)
    return timedelta(0)


def parse_jira_datetime(raw: str | None, field_name: str = "datetime") -> datetime:
    """Parsuje datę z Jiry do timezone-aware UTC.

    Obsługuje: 'Z', offsety bez dwukropka (+HHMM/-HHMM), brak strefy i None.
    """
    if not raw:
        logger.warning("Brak wartości pola '%s' w payloadzie Jiry; używam teraz() w UTC", field_name)
        return datetime.now(UTC)

    s = raw.strip().replace("Z", "+00:00")

    # Zamień końcówkę +HHMM/-HHMM na +HH:MM jeśli brakuje dwukropka
    s = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", s)

    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        logger.exception("Nie udało się sparsować daty Jiry: %r", raw)
        return datetime.now(UTC)

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)

    return dt.astimezone(UTC)
