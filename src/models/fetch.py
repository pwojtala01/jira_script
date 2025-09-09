"""src.models.fetch.py."""

from datetime import date, datetime
from enum import Enum
from typing import Any, Literal, cast

from pydantic import BaseModel, Field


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


class Metrics(BaseModel):
    """Report metrics data model."""

    story_points: float = 0.0
    time_spent_seconds: int = 0
    tasks: int = 0
    bugs: int = 0
    dev_bugs: int = 0


class EpicItem(BaseModel):
    """Report epic item data model."""

    key: str | None = None
    summary: str | None = None
    status: str | None = None
    created: str | None = None
    updated: str | None = None
    metrics: Metrics = Metrics()


class TeamBucket(BaseModel):
    """Report team bucket data model."""

    sprints: list[str] = []
    epics: list[EpicItem] = []


class QuarterlyPayload(BaseModel):
    """Report quarterly payload data model."""

    board_id: int
    date_from: date
    date_to: date
    teams: dict[str, TeamBucket]


class BulkExportRequest(BaseModel):
    """Bulk export request data model (for graph/.xlsx export)."""

    issue_keys: list[str] = []
    types: list[Literal["xlsx", "graph"]] = Field(
        default_factory=lambda: cast(list[Literal["xlsx", "graph"]], ["xlsx"])
    )
    filename: str | None = None


class BulkIssuesExportPayload(BaseModel):
    """Bulk issues export payload (for aggregation .xlsx)."""

    issue_keys: list[str]
    filename: str | None = None
