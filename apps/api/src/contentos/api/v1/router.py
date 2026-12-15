"""Root API v1 router registration."""

from fastapi import APIRouter

from contentos.api.v1.system import router as system_router
from contentos.core.audit.router import router as audit_router
from contentos.core.auth.router import router as auth_router
from contentos.core.invitations.router import router as invitations_router
from contentos.core.memberships.router import router as memberships_router
from contentos.core.organizations.router import router as organizations_router
from contentos.core.users.router import router as users_router
from contentos.core.workspaces.router import router as workspaces_router
from contentos.infra.errors import ErrorResponse
from contentos.intelligence.creators_router import router as creators_router
from contentos.intelligence.personas_router import router as personas_router

api_v1_router = APIRouter(
    prefix="/api/v1",
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
api_v1_router.include_router(system_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(users_router)
api_v1_router.include_router(organizations_router)
api_v1_router.include_router(workspaces_router)
api_v1_router.include_router(memberships_router)
api_v1_router.include_router(invitations_router)
api_v1_router.include_router(audit_router)
api_v1_router.include_router(creators_router)
api_v1_router.include_router(personas_router)
