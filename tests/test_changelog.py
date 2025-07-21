from datetime import datetime, timedelta

import pytest

from core.changelog import calc_status_time, parse_status_history
from core.models import StatusChange


def test_parse_status_history_returns_correct_changes():
    data = {
        "changelog": {
            "histories": [
                {
                    "author": {"displayName": "Jan Kowalski"},
                    "created": "2024-06-01T12:00:00.000+0000",
                    "items": [{"field": "status", "fromString": "To Do", "toString": "In Progress"}],
                },
                {
                    "author": {"displayName": "Anna Nowak"},
                    "created": "2024-06-03T15:30:00.000+0000",
                    "items": [{"field": "status", "fromString": "In Progress", "toString": "Done"}],
                },
            ]
        }
    }

    result = parse_status_history(data)

    assert len(result) == 2
    assert result[0].author == "Jan Kowalski"
    assert result[0].from_status == "To Do"
    assert result[0].to_status == "In Progress"


def test_parse_status_history_when_no_status_changes_returns_empty_list():
    data = {
        "changelog": {
            "histories": [
                {
                    "author": {"displayName": "Anna Nowak"},
                    "created": "2023-01-02T08:30:00.000+0000",
                    "items": [
                        {
                            "field": "summary",  # inna zmiana, nie "status"
                            "fromString": "Old summary",
                            "toString": "New summary",
                        }
                    ],
                }
            ]
        }
    }

    result = parse_status_history(data)

    assert result == []


def test_parse_status_history_with_multiple_status_changes():
    data = {
        "changelog": {
            "histories": [
                {
                    "author": {"displayName": "Jan Testowy"},
                    "created": "2023-01-01T10:00:00.000+0000",
                    "items": [
                        {"field": "status", "fromString": "To Do", "toString": "In Progress"},
                        {"field": "status", "fromString": "In Progress", "toString": "Done"},
                    ],
                }
            ]
        }
    }

    result = parse_status_history(data)

    assert len(result) == 2
    assert result[0].from_status == "To Do"
    assert result[0].to_status == "In Progress"
    assert result[1].from_status == "In Progress"
    assert result[1].to_status == "Done"


def test_parse_status_history_missing_author_sets_unknown():
    data = {
        "changelog": {
            "histories": [
                {
                    "created": "2023-01-01T10:00:00.000+0000",
                    "items": [{"field": "status", "fromString": "To Do", "toString": "In Progress"}],
                }
            ]
        }
    }

    result = parse_status_history(data)

    assert len(result) == 1
    assert result[0].author == "Unknown"
    assert result[0].from_status == "To Do"
    assert result[0].to_status == "In Progress"


def test_parse_status_history_missing_from_string_sets_none():
    data = {
        "changelog": {
            "histories": [
                {
                    "author": {"displayName": "Janek"},
                    "created": "2023-01-01T10:00:00.000+0000",
                    "items": [
                        {
                            "field": "status",
                            # brak fromString
                            "toString": "To Do",
                        }
                    ],
                }
            ]
        }
    }

    result = parse_status_history(data)

    assert len(result) == 1
    assert result[0].from_status is None
    assert result[0].to_status == "To Do"


def test_parse_status_history_missing_items_key():
    data = {
        "changelog": {
            "histories": [
                {
                    "author": {"displayName": "Tester"},
                    "created": "2023-01-01T10:00:00.000+0000",
                    # brak "items"
                }
            ]
        }
    }

    result = parse_status_history(data)

    assert result == []


def test_parse_status_history_with_empty_changelog():
    data = {"changelog": {"histories": []}}

    result = parse_status_history(data)

    assert result == []


def test_parse_status_history_with_no_changelog_key():
    data = {}  # całkowity brak changeloga

    result = parse_status_history(data)

    assert result == []


def test_parse_status_history_invalid_date_format_raises_value_error():
    data = {
        "changelog": {
            "histories": [
                {
                    "author": {"displayName": "Jan Error"},
                    "created": "2023/01/01 10:00:00",  # błędny format
                    "items": [{"field": "status", "fromString": "To Do", "toString": "In Progress"}],
                }
            ]
        }
    }

    with pytest.raises(ValueError):
        parse_status_history(data)


from datetime import timezone


def test_parse_status_history_full_match():
    data = {
        "changelog": {
            "histories": [
                {
                    "author": {"displayName": "Kasia"},
                    "created": "2023-01-01T12:00:00.000+0000",
                    "items": [{"field": "status", "fromString": "To Do", "toString": "In Progress"}],
                }
            ]
        }
    }

    result = parse_status_history(data)

    expected = StatusChange(
        author="Kasia",
        from_status="To Do",
        to_status="In Progress",
        changed_at=datetime(2023, 1, 1, 12, 0, 0, tzinfo=timezone.utc),
        time_spent=timedelta(0),
    )

    assert len(result) == 1

    actual = result[0]
    assert actual.author == expected.author
    assert actual.from_status == expected.from_status
    assert actual.to_status == expected.to_status
    assert actual.time_spent == expected.time_spent
    assert actual.changed_at == expected.changed_at


def test_calc_status_time():
    now = datetime.now()
    status_history = [
        StatusChange(author="user1", from_status=None, to_status="Open", changed_at=now),
        StatusChange(
            author="user2", from_status="Open", to_status="In Progress", changed_at=now + timedelta(minutes=10)
        ),
        StatusChange(
            author="user3", from_status="In Progress", to_status="Done", changed_at=now + timedelta(minutes=20)
        ),
    ]

    result = calc_status_time(status_history)

    assert result[0].time_spent == timedelta(minutes=10)
    assert result[1].time_spent == timedelta(minutes=10)
    assert result[2].time_spent == timedelta(0)
