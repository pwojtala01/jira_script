"""src.db.models.py."""

import datetime
import enum
import uuid
from typing import Any

from sqlalchemy import Enum, ForeignKey, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Base."""


class JobStatus(str, enum.Enum):
    """Job status model."""

    created = "created"
    in_progress = "in_progress"
    done = "done"
    failed = "failed"


class FetchJob(Base):
    """Fetch job model."""

    __tablename__ = "fetch_jobs"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: str(uuid.uuid4()))
    jql: Mapped[str] = mapped_column(nullable=False)
    status: Mapped[JobStatus] = mapped_column(Enum(JobStatus), default=JobStatus.created)
    result_summary: Mapped[str | None] = mapped_column(nullable=True)
    traceback: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(
        default=datetime.datetime.utcnow,
        onupdate=datetime.datetime.utcnow,
    )


class FetchJobResult(Base):
    """Model przechowujący dane z analizy."""

    __tablename__ = "fetch_job_results"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: str(uuid.uuid4()))
    job_id: Mapped[str] = mapped_column(ForeignKey("fetch_jobs.id"), nullable=False)
    issue_key: Mapped[str] = mapped_column(nullable=False, index=True, unique=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(
        default=datetime.datetime.utcnow,
        onupdate=datetime.datetime.utcnow,
    )


class CustomFieldAnalysisResult(Base):
    """Wynik analizy customowego pola."""

    __tablename__ = "custom_field_analysis_results"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: str(uuid.uuid4()))
    field_name: Mapped[str] = mapped_column(nullable=False)
    field_id: Mapped[str] = mapped_column(nullable=False)
    issue_keys: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    result: Mapped[dict[str, int]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
