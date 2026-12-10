"""Foundation system metadata endpoint under /api/v1."""

from fastapi import APIRouter, Request
from pydantic import BaseModel

from contentos import __version__

router = APIRouter(prefix="/system", tags=["system"])

PLANNED_QUEUES = (
    "ingestion",
    "analysis",
    "ai_eval",
    "analytics",
    "notifications",
    "finance_reminders",
)


class SystemInfoResponse(BaseModel):
    """Non-sensitive platform foundation metadata."""

    service: str
    version: str
    environment: str
    api_version: str
    phase: str
    planned_queues: list[str]


@router.get("/info", response_model=SystemInfoResponse, summary="Get foundation system metadata")
async def get_system_info(request: Request) -> SystemInfoResponse:
    """Return non-sensitive API and queue metadata."""
    settings = request.app.state.settings
    return SystemInfoResponse(
        service=settings.SERVICE_NAME,
        version=__version__,
        environment=settings.APP_ENV,
        api_version="v1",
        phase="phase-1-foundation",
        planned_queues=list(PLANNED_QUEUES),
    )
