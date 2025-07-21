"""src.workers.tasks.py."""

from typing import TYPE_CHECKING, Any, NoReturn, cast

from celery import Task

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

from src.core.api import JiraClient
from src.core.celery_app import celery_app
from src.db.database import SessionLocal
from src.db.models import FetchJob, FetchJobResult, JobStatus
from src.render import get_renderer
from src.utils.config import get_config
from src.utils.logging import setup_logging
from src.utils.time import convert_dates


def _job_not_found_error(job_id: str) -> NoReturn:
    v_err = f"Job {job_id} not found"
    raise ValueError(v_err)


@celery_app.task(bind=True, name="src.workers.tasks.fetch_and_render")  # type: ignore[misc]
def fetch_and_render(  # type: ignore[no-any-unimported]
    self: Task,
    job_id: str,
    jql: str,
    limit: int,
    output_type: str,
) -> dict[str, Any]:
    """Main task."""
    setup_logging()
    db: Session = SessionLocal()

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
                self.update_state(state="PROGRESS", store_result={"progress": progress})

        renderer = get_renderer(output_type)
        renderer.render(data)

        existing = db.query(FetchJobResult).filter(FetchJobResult.job_id == job_id).first()
        if existing:
            existing.data = processed_data
        else:
            result_entry = FetchJobResult(job_id=job_id, data=processed_data)
            db.add(result_entry)

        job.status = JobStatus.done
        job.result_summary = f"Fetched {len(data)} items"
        db.commit()

        return {"status": "success", "items": len(data)}
    except Exception as e:
        db.rollback()

        job = db.query(FetchJob).filter(FetchJob.id == job_id).first()
        if job is not None:
            job.status = JobStatus.failed
            job.result_summary = f"Error: {e!s}"
            db.commit()

        raise self.retry(exc=e, countdown=10, max_retries=3) from e
    finally:
        db.close()
