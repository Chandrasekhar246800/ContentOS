"""Celery Beat scheduler configuration (Phase 1 foundation — no business jobs active)."""

from datetime import timedelta

from services.workers.celery_app import create_celery_app

celery_app = create_celery_app()

# Phase 1 foundation schedule: safe internal heartbeat only (no ingestion or financial tasks)
celery_app.conf.beat_schedule = {
    "foundation-heartbeat-every-15m": {
        "task": "foundation.ping_health",
        "schedule": timedelta(minutes=15),
        "kwargs": {"correlation_id": "scheduler-heartbeat"},
        "options": {"queue": "notifications"},
    }
}
