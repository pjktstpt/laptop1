"""Celery Beat scheduler configuration helpers."""
from __future__ import annotations

from celery.schedules import crontab
from app.workers.celery_app import celery_app

DEFAULT_BEAT_SCHEDULE = {
    "discover-packages": {
        "task": "app.workers.tasks.discover_packages_task",
        "schedule": crontab(minute=0, hour="*/6"),
        "options": {"queue": "crawl"},
    },
    "check-pdf-changes": {
        "task": "app.workers.tasks.sync_packages_task",
        "schedule": crontab(minute=0, hour="*/12"),
        "options": {"queue": "sync"},
    },
    "full-reconciliation": {
        "task": "app.workers.tasks.sync_packages_task",
        "schedule": crontab(minute=0, hour=2),
        "options": {"queue": "sync"},
    },
}


def configure_beat_schedule(app=celery_app) -> dict:
    """Apply default periodic schedule to the Celery application."""
    app.conf.beat_schedule = DEFAULT_BEAT_SCHEDULE
    app.conf.timezone = "Asia/Kolkata"
    return app.conf.beat_schedule
