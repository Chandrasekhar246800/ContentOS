"""Authentication API endpoints (/api/v1/auth)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from urllib.parse import urlparse

from fastapi import (
    APIRouter,
    Cookie,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from redis.asyncio import Redis
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from contentos.core.audit.service import record_audit_event
from contentos.core.auth.schemas import (
    AuthTokenResponse,
    DevMailboxMessageResponse,
    ForgotPasswordRequest,
    LoginRequest,
    MeResponse,
    MessageResponse,
    RegisterRequest,
    RegisterResponse,
    ResendVerificationRequest,
    ResetPasswordRequest,
    VerifyEmailRequest,
)
from contentos.core.auth.service import (
    build_me_response,
    complete_password_reset,
    login_user,
    register_user,
    request_password_reset,
    resend_verification_email,
    revoke_all_user_sessions,
    rotate_refresh_token,
    verify_email_token,
)
from contentos.core.models import RefreshTokenRecord, UserSession
from contentos.infra.config import Settings
from contentos.infra.email import EmailSender
from contentos.infra.rate_limiter import RateLimiter
from contentos.infra.rls import set_rls_user_context
from contentos.infra.tenant_context import (
    AuthenticatedUser,
    get_app_settings,
    get_db,
    require_authenticated_user,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _get_email_sender(request: Request) -> EmailSender:
    return request.app.state.email_sender  # type: ignore[no-any-return]


def _get_rate_limiter(request: Request) -> RateLimiter:
    redis_client: Redis = request.app.state.redis_client
    return RateLimiter(redis_client)


def _client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def _verify_cookie_csrf_origin(
    request: Request,
    settings: Settings,
    *,
    require_origin_header: bool = True,
) -> None:
    """Enforce fail-closed Origin/Referer allowlist on cookie-authenticated endpoints."""
    origin = request.headers.get("Origin")
    referer = request.headers.get("Referer")
    allowed = set(settings.cors_origin_list)

    if origin is not None:
        if origin not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-origin request rejected.",
            )
        return
    if referer is not None:
        parsed = urlparse(referer)
        ref_origin = f"{parsed.scheme}://{parsed.netloc}"
        if ref_origin not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-origin referer rejected.",
            )
        return
    if require_origin_header:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing Origin or Referer header on cookie-authenticated request.",
        )


def _set_refresh_cookie(response: Response, raw_token: str, settings: Settings) -> None:
    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        path=settings.REFRESH_COOKIE_PATH,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path=settings.REFRESH_COOKIE_PATH,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
    )


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> RegisterResponse:
    settings = get_app_settings(request)
    return await register_user(
        session,
        payload=payload,
        settings=settings,
        email_sender=_get_email_sender(request),
        correlation_id=getattr(request.state, "correlation_id", None),
        client_ip=_client_ip(request),
    )


@router.post("/login", response_model=AuthTokenResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    settings = get_app_settings(request)
    token_response, raw_refresh = await login_user(
        session,
        email_raw=payload.email,
        password=payload.password,
        settings=settings,
        rate_limiter=_get_rate_limiter(request),
        correlation_id=getattr(request.state, "correlation_id", None),
        client_ip=_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )
    _set_refresh_cookie(response, raw_refresh, settings)
    return token_response


@router.post("/refresh", response_model=AuthTokenResponse)
async def refresh_session(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    settings = get_app_settings(request)
    _verify_cookie_csrf_origin(request, settings)
    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    if not raw_refresh:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh cookie missing.",
        )

    try:
        token_response, new_refresh = await rotate_refresh_token(
            session,
            raw_refresh_token=raw_refresh,
            settings=settings,
            correlation_id=getattr(request.state, "correlation_id", None),
            client_ip=_client_ip(request),
        )
    except HTTPException:
        _clear_refresh_cookie(response, settings)
        raise

    _set_refresh_cookie(response, new_refresh, settings)
    return token_response


@router.post("/logout", response_model=MessageResponse)
async def logout(
    request: Request,
    response: Response,
    user: AuthenticatedUser = Depends(require_authenticated_user),
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    settings = get_app_settings(request)
    _verify_cookie_csrf_origin(request, settings)
    now = datetime.now(UTC)

    await session.execute(
        update(UserSession)
        .where(UserSession.id == user.session_id, UserSession.user_id == user.user_id)
        .values(revoked_at=now, revoked_reason="user_logout")
    )
    await session.execute(
        update(RefreshTokenRecord)
        .where(RefreshTokenRecord.session_id == user.session_id)
        .values(revoked_at=now)
    )
    await set_rls_user_context(session, user.user_id)
    await record_audit_event(
        session,
        action="auth.logout",
        resource_type="user_session",
        resource_id=str(user.session_id),
        actor_user_id=user.user_id,
        correlation_id=user.correlation_id,
        raw_ip=user.client_ip,
    )
    await session.commit()
    _clear_refresh_cookie(response, settings)
    return MessageResponse(message="Logged out successfully.")


@router.post("/logout-all", response_model=MessageResponse)
async def logout_all_sessions(
    request: Request,
    response: Response,
    user: AuthenticatedUser = Depends(require_authenticated_user),
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    settings = get_app_settings(request)
    _verify_cookie_csrf_origin(request, settings)

    await revoke_all_user_sessions(session, user_id=user.user_id, reason="user_logout_all")
    await set_rls_user_context(session, user.user_id)
    await record_audit_event(
        session,
        action="auth.logout_all",
        resource_type="user",
        resource_id=str(user.user_id),
        actor_user_id=user.user_id,
        correlation_id=user.correlation_id,
        raw_ip=user.client_ip,
    )
    await session.commit()
    _clear_refresh_cookie(response, settings)
    return MessageResponse(message="All active sessions have been revoked.")


@router.get("/me", response_model=MeResponse)
async def get_me(
    user: AuthenticatedUser = Depends(require_authenticated_user),
    session: AsyncSession = Depends(get_db),
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
) -> MeResponse:
    requested_ws: uuid.UUID | None = None
    if x_workspace_id:
        try:
            requested_ws = uuid.UUID(x_workspace_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid X-Workspace-Id header.",
            ) from exc
    return await build_me_response(
        session, user_id=user.user_id, requested_workspace_id=requested_ws
    )


@router.post("/verify-email", response_model=MessageResponse)
async def verify_email(
    payload: VerifyEmailRequest,
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    await verify_email_token(
        session,
        raw_token=payload.token,
        correlation_id=getattr(request.state, "correlation_id", None),
        client_ip=_client_ip(request),
    )
    return MessageResponse(message="Email verified successfully.")


@router.post("/resend-verification", response_model=MessageResponse)
async def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    settings = get_app_settings(request)
    await resend_verification_email(
        session,
        email_raw=payload.email,
        settings=settings,
        email_sender=_get_email_sender(request),
        rate_limiter=_get_rate_limiter(request),
        client_ip=_client_ip(request),
    )
    return MessageResponse(
        message="If an unverified account exists for that email, a verification link was issued."
    )


@router.post("/forgot-password", response_model=MessageResponse)
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    settings = get_app_settings(request)
    await request_password_reset(
        session,
        email_raw=payload.email,
        settings=settings,
        email_sender=_get_email_sender(request),
        rate_limiter=_get_rate_limiter(request),
        correlation_id=getattr(request.state, "correlation_id", None),
        client_ip=_client_ip(request),
    )
    return MessageResponse(
        message="If an account exists for that email, password reset instructions have been sent."
    )


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    settings = get_app_settings(request)
    await complete_password_reset(
        session,
        raw_token=payload.token,
        new_password=payload.new_password,
        correlation_id=getattr(request.state, "correlation_id", None),
        client_ip=_client_ip(request),
    )
    _clear_refresh_cookie(response, settings)
    return MessageResponse(
        message="Password reset successful. Please sign in with your new password."
    )


@router.get(
    "/_dev/mailbox",
    response_model=list[DevMailboxMessageResponse],
    include_in_schema=False,
)
async def dev_mailbox(
    request: Request,
    email: str | None = Query(default=None),
) -> list[DevMailboxMessageResponse]:
    """Development/test-only captured email inspection endpoint (disabled in staging/prod)."""
    settings = get_app_settings(request)
    if settings.APP_ENV not in ("development", "test"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")
    sender = _get_email_sender(request)
    captured = await sender.list_captured(to_email=email)
    return [
        DevMailboxMessageResponse(
            to_email=item.to_email,
            subject=item.subject,
            template_name=item.template_name,
            token=item.token,
            action_url=item.action_url,
            sent_at=item.sent_at,
        )
        for item in captured
    ]


# Keep unused Cookie import referenced cleanly if needed by OpenAPI inspection
_COOKIE_TYPE = Cookie
