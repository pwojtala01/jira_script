"""Celery configuration."""

from celery import Celery

celery_app = Celery(
    "jira_analyzer",
    broker="redis://localhost:6379/0",
    backend="redis://localhost:6379/0",
)

celery_app.conf.task_routes = {
    "src.workers.tasks.fetch_and_render": {"queue": "jira_queue"},
}

celery_app.conf.update(
    result_expires=3600,
)

celery_app.autodiscover_tasks(["src.workers"])
