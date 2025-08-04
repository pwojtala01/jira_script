"""Celery configuration."""

import os

from celery import Celery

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

celery_app.conf.update(
    result_expires=3600,
)

celery_app.autodiscover_tasks(["src.workers"])
