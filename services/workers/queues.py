"""Explicit Celery queue topology and task routing for ContentOS."""

from kombu import Exchange, Queue  # type: ignore[attr-defined]

PLANNED_QUEUE_NAMES: tuple[str, ...] = (
    "ingestion",
    "analysis",
    "ai_eval",
    "analytics",
    "notifications",
    "finance_reminders",
)

CELERY_QUEUES: tuple[Queue, ...] = tuple(
    Queue(name, Exchange(name), routing_key=name) for name in PLANNED_QUEUE_NAMES
)

TASK_ROUTES: dict[str, dict[str, str]] = {
    "foundation.ping_health": {"queue": "notifications", "routing_key": "notifications"},
    "foundation.retry_demo": {"queue": "notifications", "routing_key": "notifications"},
    "contentos.ingestion.*": {"queue": "ingestion", "routing_key": "ingestion"},
    "contentos.analysis.*": {"queue": "analysis", "routing_key": "analysis"},
    "contentos.ai_eval.*": {"queue": "ai_eval", "routing_key": "ai_eval"},
    "contentos.analytics.*": {"queue": "analytics", "routing_key": "analytics"},
    "contentos.notifications.*": {"queue": "notifications", "routing_key": "notifications"},
    "contentos.finance_reminders.*": {
        "queue": "finance_reminders",
        "routing_key": "finance_reminders",
    },
}
