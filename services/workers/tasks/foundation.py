"""Safe, non-business Phase 1 foundation demonstration tasks."""

import structlog
from celery import Task

from services.workers.celery_app import celery_app

logger = structlog.get_logger("contentos.worker.foundation")


@celery_app.task(
    name="foundation.ping_health",
    bind=True,
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
)
def ping_health(self: Task, correlation_id: str | None = None) -> dict[str, str | None]:
    """Safe demonstration task verifying Celery worker execution and structured logging."""
    job_id = str(self.request.id) if self.request.id else None
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(
        job_id=job_id,
        correlation_id=correlation_id,
    )
    try:
        logger.info("foundation_ping_health_executed", queue="notifications")
        return {
            "status": "pong",
            "job_id": job_id,
            "correlation_id": correlation_id,
            "queue": "notifications",
        }
    finally:
        structlog.contextvars.clear_contextvars()


@celery_app.task(
    name="foundation.retry_demo",
    bind=True,
    max_retries=2,
    default_retry_delay=1,
)
def retry_demo(self: Task, fail_until_attempt: int = 1) -> dict[str, int | str]:
    """Deterministic task for verifying retry behavior in automated tests."""
    attempt = self.request.retries
    if attempt < fail_until_attempt:
        raise self.retry(exc=RuntimeError(f"Simulated transient failure on attempt {attempt}"))
    return {"status": "recovered", "attempts": attempt}
