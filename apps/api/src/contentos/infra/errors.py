"""Standardized RFC 7807-aligned API error responses and exception handlers."""

from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class ErrorResponse(BaseModel):
    """Canonical error response schema."""

    error_code: str
    message: str
    details: Any | None = None
    correlation_id: str | None = None


def _get_correlation_id(request: Request) -> str | None:
    return getattr(request.state, "correlation_id", None)


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    payload = ErrorResponse(
        error_code=f"HTTP_{exc.status_code}",
        message=str(exc.detail),
        details=None,
        correlation_id=_get_correlation_id(request),
    )
    return JSONResponse(status_code=exc.status_code, content=payload.model_dump())


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    payload = ErrorResponse(
        error_code="VALIDATION_ERROR",
        message="Request validation failed.",
        details=exc.errors(),
        correlation_id=_get_correlation_id(request),
    )
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=payload.model_dump(),
    )


async def unhandled_exception_handler(request: Request, _exc: Exception) -> JSONResponse:
    payload = ErrorResponse(
        error_code="INTERNAL_SERVER_ERROR",
        message="An unexpected internal error occurred.",
        details=None,
        correlation_id=_get_correlation_id(request),
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=payload.model_dump(),
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers on the FastAPI application."""
    app.add_exception_handler(HTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(
        RequestValidationError,
        validation_exception_handler,  # type: ignore[arg-type]
    )
    app.add_exception_handler(Exception, unhandled_exception_handler)
