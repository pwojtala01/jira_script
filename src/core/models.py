"""src.core.models.py."""

from datetime import datetime, timedelta
from typing import Any

from pydantic import BaseModel, EmailStr, HttpUrl


class StatusChange(BaseModel):
    """Status change data model."""

    author: str
    from_status: str | None
    to_status: str
    changed_at: datetime
    time_spent: timedelta = timedelta(0)


class IssueData(BaseModel):
    """Issue data model."""

    key: str
    issue_id: str
    summary: str
    status_history: list[StatusChange]
    assignee: str
    full_time: timedelta = timedelta(0)
    custom_fields: dict[str, Any]
    created: datetime


class Config(BaseModel):
    """Config data model."""

    email: EmailStr
    api_token: str
    jira_url: HttpUrl
    instance_id: str
    query_hash: str
