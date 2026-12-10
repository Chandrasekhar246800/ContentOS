"""Celery application factory and worker initialization."""

import os
from typing import Any

from celery import Celery
from celery.signals import setup_logging

from contentos.infra.logging import configure_logging
from services.workers.queues import CELERY_QUEUES, TASK_ROUTES


def create_celery_app() -> Celery:
    """Create and configure Celery app using environment broker/backend URLs."""
    broker_url = os.getenv("CELERY_BROKER_URL") or os.getenv("REDIS_URL")
    result_backend = os.getenv("CELERY_RESULT_BACKEND") or os.getenv("REDIS_URL")
    if not broker_url:
        broker_url = "redis://localhost:6379/0"
    if not result_backend:
        result_backend = "redis://localhost:6379/1"

    app = Celery(
        "contentos",
        broker=broker_url,
        backend=result_backend,
        include=["services.workers.tasks.foundation"],
    )

    app.conf.update(
        task_queues=CELERY_QUEUES,
        task_routes=TASK_ROUTES,
        task_default_queue="notifications",
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        enable_utc=True,
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        task_track_started=True,
        worker_prefetch_multiplier=1,
        task_soft_time_limit=120,
        task_time_limit=180,
        broker_connection_retry_on_startup=True,
        result_expires=3600,
        worker_hijack_root_logger=False,
    )
    return app


@setup_logging.connect
def _configure_worker_logging(**_kwargs: Any) -> None:
    configure_logging(
        service_name="contentos-worker",
        environment=os.getenv("APP_ENV", "development"),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
    )


celery_app = create_celery_app()
