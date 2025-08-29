"""src.core.celery_app.py."""

import os

from celery import Celery
from celery.schedules import crontab

redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")

celery_app = Celery(
    "jira_analyzer",
    broker=redis_url,
)

celery_app.conf.update(
    result_backend=redis_url,
    result_expires=3600,
    task_track_started=True,
)

celery_app.conf.task_routes = {
    "src.workers.tasks.fetch_and_render": {"queue": "jira_queue"},
    "src.workers.tasks.analyze_custom_field": {"queue": "jira_queue"},
}

celery_app.autodiscover_tasks(["src.workers"])

celery_app.conf.timezone = "Europe/Warsaw"
celery_app.conf.beat_schedule = {
    "full-db-refresh-every-6h": {
        "task": "src.workers.tasks.full_db_refresh",
        "schedule": crontab(minute=0, hour="*/6"),
        "options": {"queue": "refresh"},
    },
}
