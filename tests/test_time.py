from datetime import timedelta

from utils.time import format_timedelta, parse_time_spent


def test_parse_time_spent():
    assert parse_time_spent("") == timedelta(0)
    assert parse_time_spent("2 days") == timedelta(days=2)
    assert parse_time_spent("3 hours") == timedelta(hours=3)
    assert parse_time_spent("15 minutes") == timedelta(minutes=15)
    assert parse_time_spent("1 day 2 hours 30 minutes") == timedelta(days=1, hours=2, minutes=30)
    assert parse_time_spent("5 days 0 hours 0 minutes") == timedelta(days=5)
    assert parse_time_spent("1 day 1 hour 1 minute") == timedelta(days=1, hours=1, minutes=1)


def test_format_timedelta():
    assert format_timedelta(timedelta(0)) == "less than minute"
    assert format_timedelta(timedelta(days=1)) == "1 days"
    assert format_timedelta(timedelta(hours=3)) == "3 hours"
    assert format_timedelta(timedelta(minutes=45)) == "45 minutes"
    assert format_timedelta(timedelta(days=1, hours=2, minutes=30)) == "1 days 2 hours 30 minutes"
    assert format_timedelta(timedelta(days=0, hours=0, minutes=0)) == "less than minute"
