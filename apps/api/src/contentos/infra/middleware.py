"""HTTP request correlation and request logging middleware."""

import time
import uuid
from collections.abc import Awaitable, Callable

import structlog
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

CORRELATION_HEADER = "X-Correlation-ID"
REQUEST_HEADER = "X-Request-ID"

logger = structlog.get_logger("contentos.http")


def _sanitize_header_id(raw_value: str | None) -> str:
    if not raw_value:
        return str(uuid.uuid4())
    cleaned = raw_value.strip()
    if not cleaned or len(cleaned) > 128:
        return str(uuid.uuid4())
    return cleaned


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """Attach correlation_id and request_id to structlog context and response headers."""

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        correlation_id = _sanitize_header_id(request.headers.get(CORRELATION_HEADER))
        request_id = _sanitize_header_id(request.headers.get(REQUEST_HEADER))

        request.state.correlation_id = correlation_id
        request.state.request_id = request_id

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            correlation_id=correlation_id,
            request_id=request_id,
        )

        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            logger.exception(
                "http_request_failed",
                method=request.method,
                path=request.url.path,
                duration_ms=duration_ms,
            )
            structlog.contextvars.clear_contextvars()
            raise

        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers[CORRELATION_HEADER] = correlation_id
        response.headers[REQUEST_HEADER] = request_id

        logger.info(
            "http_request_completed",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=duration_ms,
        )
        structlog.contextvars.clear_contextvars()
        return response
