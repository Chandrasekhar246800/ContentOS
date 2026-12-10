"""Root API v1 router registration."""

from fastapi import APIRouter

from contentos.api.v1.system import router as system_router
from contentos.infra.errors import ErrorResponse

api_v1_router = APIRouter(
    prefix="/api/v1",
    responses={
        400: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
api_v1_router.include_router(system_router)
