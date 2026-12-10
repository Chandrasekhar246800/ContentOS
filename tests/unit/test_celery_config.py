"""Unit tests for Celery queue routing, worker config, and demonstration tasks."""

from __future__ import annotations

import pytest

from services.scheduler.beat_app import celery_app as beat_celery_app
from services.workers.celery_app import celery_app
from services.workers.queues import PLANNED_QUEUE_NAMES
from services.workers.tasks.foundation import ping_health, retry_demo


def test_celery_preserves_all_six_planned_queues() -> None:
    configured_queues = {q.name for q in celery_app.conf.task_queues}
    assert set(PLANNED_QUEUE_NAMES) == {
        "ingestion",
        "analysis",
        "ai_eval",
        "analytics",
        "notifications",
        "finance_reminders",
    }
    assert configured_queues == set(PLANNED_QUEUE_NAMES)


def test_celery_explicit_routing_and_reliability_defaults() -> None:
    routes = celery_app.conf.task_routes
    assert routes["contentos.ingestion.*"]["queue"] == "ingestion"
    assert routes["contentos.analysis.*"]["queue"] == "analysis"
    assert routes["contentos.ai_eval.*"]["queue"] == "ai_eval"
    assert routes["contentos.analytics.*"]["queue"] == "analytics"
    assert routes["contentos.notifications.*"]["queue"] == "notifications"
    assert routes["contentos.finance_reminders.*"]["queue"] == "finance_reminders"
    assert celery_app.conf.task_acks_late is True
    assert celery_app.conf.task_reject_on_worker_lost is True
    assert celery_app.conf.task_serializer == "json"


def test_scheduler_loads_foundation_schedule() -> None:
    assert "foundation-heartbeat-every-15m" in beat_celery_app.conf.beat_schedule
    entry = beat_celery_app.conf.beat_schedule["foundation-heartbeat-every-15m"]
    assert entry["task"] == "foundation.ping_health"


def test_ping_health_and_retry_demo_eager_execution() -> None:
    from celery.exceptions import Retry

    celery_app.conf.task_always_eager = True
    try:
        res = ping_health.apply(kwargs={"correlation_id": "test-corr-1"}).get()
        assert res["status"] == "pong"
        assert res["correlation_id"] == "test-corr-1"
        assert res["queue"] == "notifications"

        # Attempt 0 triggers Celery Retry exception when fail_until_attempt=1
        with pytest.raises(Retry):
            retry_demo.apply(kwargs={"fail_until_attempt": 1}, throw=True)

        # Retry attempt 1 succeeds cleanly
        recovered = retry_demo.apply(kwargs={"fail_until_attempt": 1}, retries=1).get()
        assert recovered == {"status": "recovered", "attempts": 1}

        # Exhausting max_retries=2 raises the underlying RuntimeError
        with pytest.raises(RuntimeError):
            retry_demo.apply(kwargs={"fail_until_attempt": 5}, retries=2, throw=True)
    finally:
        celery_app.conf.task_always_eager = False
