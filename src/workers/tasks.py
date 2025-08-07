"""src.workers.tasks.py."""

import os
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, NoReturn, cast

from celery import Task
from sqlalchemy.orm.attributes import flag_modified

from src.core.custom_field import custom_field_analyzer

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


from src.core.api import JiraClient
from src.core.celery_app import celery_app
from src.db.database import SessionLocal
from src.db.models import CustomFieldAnalysisResult, FetchJob, FetchJobResult, JobStatus
from src.render import get_renderer
from src.utils.config import get_config
from src.utils.logging import setup_logging
from src.utils.time import convert_dates


def _job_not_found_error(job_id: str) -> NoReturn:
    v_err = f"Job {job_id} not found"
    raise ValueError(v_err)


@celery_app.task(bind=True, name="src.workers.tasks.fetch_and_render")
def fetch_and_render(  # type: ignore[no-any-unimported]  # noqa: PLR0915, PLR0912, C901
    self: Task,
    job_id: str,
    jql: str,
    limit: int,
    output_type: str,
) -> None:
    """Main task."""
    setup_logging()
    db: Session = SessionLocal()
    hour_in_sec = 3600

    try:
        job = db.query(FetchJob).filter(FetchJob.id == job_id).first()
        if not job:
            _job_not_found_error(job_id)

        job.status = JobStatus.in_progress
        db.commit()

        config = get_config()
        jira = JiraClient(config)
        data = jira.get_all_data(jql, limit)

        total = len(data)
        processed_data: list[dict[str, Any]] = []
        for i, item in enumerate(data):
            converted = cast("dict[str, Any]", convert_dates(item.dict()))
            processed_data.append(converted)

            if i % max(1, total // 10) == 0 or i == total - 1:
                progress = int((i + 1) / total * 100)
                self.update_state(
                    state="PROGRESS",
                    meta={"status": "progress", "progress": progress, "pid": os.getpid()},
                )

        renderer = get_renderer(output_type)
        renderer.render(data)

        for d in processed_data:
            issue_key = d.get("key")
            if not issue_key:
                continue

            existing = db.query(FetchJobResult).filter(FetchJobResult.issue_key == issue_key).first()
            if existing is not None and existing.updated_at.tzinfo is None:
                existing.updated_at = existing.updated_at.replace(tzinfo=timezone.utc)

            if existing:
                age = datetime.now(timezone.utc) - existing.updated_at
                if age.total_seconds() > hour_in_sec:
                    existing.data = d
                    existing.job_id = job_id
                    flag_modified(existing, "data")
                    db.add(existing)
                else:
                    existing.job_id = job_id
                    db.add(existing)
            else:
                result_entry = FetchJobResult(job_id=job_id, issue_key=issue_key, data=d)
                db.add(result_entry)

        job.status = JobStatus.done
        job.result_summary = f"Fetched {len(data)} items"
        db.commit()

        self.update_state(state="SUCCESS", meta={"status": "success", "items": len(data)})
    except Exception as e:
        db.rollback()

        job = db.query(FetchJob).filter(FetchJob.id == job_id).first()
        if job is not None:
            job.status = JobStatus.failed
            job.result_summary = f"Error: {e!s}"
            db.commit()

        self.update_state(
            state="FAILURE",
            meta={
                "status": "failed",
                "error": str(e),
                "exc_type": type(e).__name__,
            },
        )

        raise self.retry(exc=e, countdown=10, max_retries=3) from e
    finally:
        db.close()


@celery_app.task(bind=True, name="src.workers.tasks.analyze_custom_field")
def analyze_custom_field(_: Task, field_to_analyze: str, issue_keys: list[str]) -> dict[str, Any]:  # type: ignore[no-any-unimported]
    """Analyze custom field task."""
    config = get_config()
    jira = JiraClient(config)

    field_to_analyze_id = jira.find_field_id(field_to_analyze)
    if not field_to_analyze_id:
        rnt_err = f"Nie znaleziono pola o nazwie {field_to_analyze}"
        raise RuntimeError(rnt_err)

    with SessionLocal() as db:
        result = {"null": 0, "fake": 0, "real": 0}
        processed_issue_keys = []

        for issue_key in issue_keys:
            task = db.query(FetchJobResult).filter(FetchJobResult.issue_key == issue_key).first()
            if not task:
                continue

            issue = task.data
            try:
                processed_issue_keys.append(issue_key)
                category = custom_field_analyzer(field_to_analyze_id, issue)
                if category in result:
                    result[category] += 1
                else:
                    result.setdefault(category, 0)
                    result[category] += 1
            except Exception as e:
                r_err = f"Błąd analizowania issue {issue_key}: {e!s}"
                raise RuntimeError(r_err) from e

        db_result = CustomFieldAnalysisResult(
            field_name=field_to_analyze,
            field_id=field_to_analyze_id,
            issue_keys=processed_issue_keys,
            result=result,
        )
        db.add(db_result)
        db.commit()

    return {"field_name": field_to_analyze, "issue_keys": processed_issue_keys}
