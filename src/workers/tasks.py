"""src.workers.tasks.py."""

import os
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, NoReturn, cast

from celery import Task
from celery.utils.log import get_task_logger
from redis import Redis
from sqlalchemy.orm.attributes import flag_modified

from src.core.custom_field import custom_field_analyzer

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


from src.core.api import JiraClient
from src.core.celery_app import celery_app
from src.core.sync import sync_issues_by_keys
from src.db.database import SessionLocal
from src.db.models import CustomFieldAnalysisResult, FetchJob, FetchJobResult, JobStatus
from src.render import get_renderer
from src.utils.config import get_config
from src.utils.logging import setup_logging
from src.utils.time import convert_dates

logger = get_task_logger(__name__)


def _get_redis() -> Redis:
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    return Redis.from_url(redis_url)


def _acquire_lock(name: str, ttl: int) -> str | None:
    r = _get_redis()
    token = str(uuid.uuid4())
    if r.set(name, token, nx=True, ex=ttl):
        return token
    return None


def _release_lock(name: str, token: str) -> None:
    r = _get_redis()
    val = r.get(name)
    if isinstance(val, bytes) and val.decode() == token:
        r.delete(name)


def _job_not_found_error(job_id: str) -> NoReturn:
    v_err = f"Job {job_id} not found"
    raise ValueError(v_err)


@celery_app.task(bind=True, name="src.workers.tasks.fetch_and_render")
def fetch_and_render(  # noqa: PLR0915, PLR0912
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

        # 👇 początek: progress=0
        logger.info(">>> update_state: start (0%%)")
        self.update_state(state="PROGRESS", meta={"progress": 0})

        config = get_config()
        jira = JiraClient(config)

        def _progress_cb(done: int, total: int, pct: int) -> None:
            try:
                self.update_state(state="PROGRESS", meta={"progress": pct})
                logger.info(">>> update_state: %d%%", pct)
            except Exception:
                pass

        data = jira.get_all_data(jql, limit, batch_size=15, on_progress=_progress_cb)

        total = len(data)
        if total == 0:
            logger.info("Brak danych do przetworzenia")
            self.update_state(state="SUCCESS", meta={"progress": 100, "items": 0})
            job.status = JobStatus.done
            job.result_summary = "Fetched 0 items"
            db.commit()
            return

        processed_data: list[dict[str, Any]] = []
        for item in data:
            converted = cast("dict[str, Any]", convert_dates(item.dict()))
            processed_data.append(converted)

        renderer = get_renderer(output_type)
        renderer.render(data)

        for d in processed_data:
            issue_key = d.get("key")
            if not issue_key:
                continue

            existing = db.query(FetchJobResult).filter(FetchJobResult.issue_key == issue_key).first()
            if existing is not None and existing.updated_at.tzinfo is None:
                existing.updated_at = existing.updated_at.replace(tzinfo=UTC)

            if existing:
                age = datetime.now(UTC) - existing.updated_at
                if age.total_seconds() > hour_in_sec:
                    existing.data = d
                    existing.job_id = job_id
                    existing.updated_at = datetime.now(UTC)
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

        # 👇 koniec: progress=100
        logger.info(">>> update_state: SUCCESS (100%%)")
        self.update_state(state="SUCCESS", meta={"progress": 100, "items": len(data)})

    except Exception as e:
        db.rollback()

        job = db.query(FetchJob).filter(FetchJob.id == job_id).first()
        if job is not None:
            job.status = JobStatus.failed
            job.result_summary = f"Error: {e!s}"
            db.commit()

        self.update_state(
            state="FAILURE",
            meta={"error": str(e), "exc_type": type(e).__name__},
        )

        raise self.retry(exc=e, countdown=10, max_retries=3) from e
    finally:
        db.close()


@celery_app.task(bind=True, name="src.workers.tasks.analyze_custom_field")
def analyze_custom_field(_: Task, field_to_analyze: str, issue_keys: list[str]) -> dict[str, Any]:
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


@celery_app.task(bind=True, name="src.workers.tasks.full_db_refresh")
def full_db_refresh(self: Task, batch_size: int = 100) -> int:
    """Odświeża wszystkie zgłoszenia z bazy, używając sync_issues_by_keys."""
    setup_logging()
    refreshed = 0
    db: Session = SessionLocal()

    try:
        # Pobierz wszystkie issue_key z bazy
        keys = [row.issue_key for row in db.query(FetchJobResult.issue_key).all()]

        if not keys:
            logger.info("Brak zgłoszeń w bazie do odświeżenia.")
            return 0

        logger.info("Rozpoczynam odświeżanie %d zgłoszeń", len(keys))

        # Batchowanie
        for i in range(0, len(keys), batch_size):
            batch = keys[i : i + batch_size]
            count = sync_issues_by_keys(batch)
            refreshed += count

            logger.info(
                "Odświeżono batch %d-%d (%d zgłoszeń)",
                i,
                i + len(batch) - 1,
                count,
            )

        logger.info("Zakończono odświeżanie. Łącznie %d zgłoszeń.", refreshed)
        return refreshed

    except Exception as e:
        logger.exception("Błąd podczas full_db_refresh: %s", e)
        raise
    finally:
        db.close()
