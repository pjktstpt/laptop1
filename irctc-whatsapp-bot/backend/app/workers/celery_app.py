"""Celery application configuration."""
from celery import Celery
from celery.schedules import crontab
from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "irctc_chatbot",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Kolkata",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_queues={
        "default": {"exchange": "default", "routing_key": "default"},
        "high_priority": {"exchange": "high_priority", "routing_key": "high_priority"},
        "crawl": {"exchange": "crawl", "routing_key": "crawl"},
        "extract": {"exchange": "extract", "routing_key": "extract"},
        "sync": {"exchange": "sync", "routing_key": "sync"},
    },
    task_default_queue="default",
    beat_schedule={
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
    },
)
