"""Data models for responses."""

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel


class FetchStatusResponse(BaseModel):
    """Fetch status response model."""

    task_id: str
    status: str
    traceback: str | None = None
    result: Any | None = None


class JobStatus(str, Enum):
    """Job status model."""

    created = "created"
    in_progress = "in_progress"
    done = "done"
    failed = "failed"


class FetchJobResponse(BaseModel):
    """Fetch job response model."""

    id: str
    jql: str
    status: JobStatus
    result_summary: str | None = None
    traceback: str | None = None
    created_at: datetime
    updated_at: datetime

    class Config:
        """Config."""

        from_attributes = True


class FieldAnalysisRequest(BaseModel):
    """Request field analysis model."""

    field_to_analyze: str
    issue_keys: list[str]


class FccVersionDataRequest(BaseModel):
    """Request fcc version data model."""

    issue_keys: list[dict[str, str]]
    fcc_cross_version: str
