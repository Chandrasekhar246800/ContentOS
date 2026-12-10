"""Structured JSON logging with correlation/request/job context and secret redaction."""

import logging
import re
import sys
from typing import Any

import structlog

REDACTED = "***REDACTED***"

SENSITIVE_KEYS = frozenset(
    {
        "password",
        "passwd",
        "secret",
        "token",
        "access_token",
        "refresh_token",
        "api_key",
        "apikey",
        "authorization",
        "cookie",
        "set-cookie",
        "database_url",
        "database_migration_url",
        "redis_url",
        "celery_broker_url",
        "celery_result_backend",
        "dsn",
        "credentials",
        "private_key",
    }
)

_URL_CREDENTIALS_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://[^:/@\s]+:)([^@\s]+)(@)")
_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)


def redact_string(value: str) -> str:
    """Mask embedded credentials in URLs or Authorization headers."""
    masked = _URL_CREDENTIALS_RE.sub(r"\1***\3", value)
    return _BEARER_RE.sub(r"\1" + REDACTED, masked)


def redact_value(key: str, value: Any) -> Any:
    """Recursively mask sensitive fields in structured log payloads."""
    normalized_key = key.lower().strip()
    if normalized_key in SENSITIVE_KEYS or any(
        marker in normalized_key for marker in ("password", "secret", "token", "api_key")
    ):
        return REDACTED

    if isinstance(value, dict):
        return {str(k): redact_value(str(k), v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_value(key, item) for item in value]
    if isinstance(value, str):
        return redact_string(value)
    return value


def _redaction_processor(
    _logger: Any, _method_name: str, event_dict: dict[str, Any]
) -> dict[str, Any]:
    return {k: redact_value(k, v) for k, v in event_dict.items()}


def _add_service_context(service_name: str, environment: str) -> Any:
    def processor(_logger: Any, _method_name: str, event_dict: dict[str, Any]) -> dict[str, Any]:
        event_dict.setdefault("service", service_name)
        event_dict.setdefault("environment", environment)
        event_dict.setdefault("correlation_id", None)
        return event_dict

    return processor


def configure_logging(
    service_name: str = "contentos-api",
    environment: str = "development",
    log_level: str = "INFO",
) -> None:
    """Configure structlog and stdlib logging for structured JSON output."""
    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True, key="timestamp"),
        _add_service_context(service_name, environment),
        _redaction_processor,
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, log_level.upper(), logging.INFO)
        ),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=False,
    )

    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, log_level.upper(), logging.INFO),
        force=True,
    )
    for noisy_logger in ("uvicorn.access",):
        logging.getLogger(noisy_logger).setLevel(logging.WARNING)
