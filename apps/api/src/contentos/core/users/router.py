"""User account profile and session management endpoints (/api/v1/users)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from contentos.core.audit.service import record_audit_event
from contentos.core.auth.schemas import MessageResponse, SafeUserInfo
from contentos.core.auth.service import _to_safe_user
from contentos.core.models import EmailVerification, RefreshTokenRecord, User, UserSession
from contentos.core.users.schemas import (
    ChangePasswordRequest,
    UserProfileUpdateRequest,
    UserSessionResponse,
)
from contentos.infra.email import EmailSender
from contentos.infra.security import (
    generate_opaque_token,
    hash_password,
    hash_token,
    normalize_email,
    validate_password_strength,
    verify_password,
)
from contentos.infra.tenant_context import (
    AuthenticatedUser,
    get_app_settings,
    get_db,
    require_authenticated_user,
)

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=SafeUserInfo)
async def get_user_profile(
    auth_user: AuthenticatedUser = Depends(require_authenticated_user),
    session: AsyncSession = Depends(get_db),
) -> SafeUserInfo:
    user = (await session.execute(select(User).where(User.id == auth_user.user_id))).scalar_one()
    return _to_safe_user(user)


@router.patch("/me", response_model=SafeUserInfo)
async def update_user_profile(
    payload: UserProfileUpdateRequest,
    request: Request,
    auth_user: AuthenticatedUser = Depends(require_authenticated_user),
    session: AsyncSession = Depends(get_db),
) -> SafeUserInfo:
    settings = get_app_settings(request)
    email_sender: EmailSender = request.app.state.email_sender
    user = (await session.execute(select(User).where(User.id == auth_user.user_id))).scalar_one()

    changed_fields: list[str] = []
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
        changed_fields.append("full_name")
    if payload.timezone is not None:
        user.timezone = payload.timezone.strip()
        changed_fields.append("timezone")
    if payload.avatar_url is not None:
        url = payload.avatar_url.strip()
        if url and not (url.startswith("https://") or url.startswith("http://")):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Avatar URL must use http or https.",
            )
        user.avatar_url = url or None
        changed_fields.append("avatar_url")

    verify_token_to_send: tuple[str, str] | None = None
    if payload.email is not None:
        new_email = normalize_email(payload.email)
        if new_email != user.email:
            clash = (
                await session.execute(
                    select(User.id).where(
                        User.email == new_email,
                        User.id != user.id,
                        User.deleted_at.is_(None),
                    )
                )
            ).scalar_one_or_none()
            if clash is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Unable to update email address.",
                )
            user.email = new_email
            user.is_verified = False
            user.email_verified_at = None
            raw_token = generate_opaque_token()
            session.add(
                EmailVerification(
                    user_id=user.id,
                    email=new_email,
                    token_hash=hash_token(raw_token),
                    expires_at=datetime.now(UTC)
                    + timedelta(minutes=settings.EMAIL_VERIFICATION_EXPIRE_MINUTES),
                )
            )
            verify_token_to_send = (new_email, raw_token)
            changed_fields.append("email_reverification_required")

    await record_audit_event(
        session,
        action="user.profile_updated",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
        metadata={"changed_fields": changed_fields},
        correlation_id=auth_user.correlation_id,
        raw_ip=auth_user.client_ip,
    )
    await session.commit()
    await session.refresh(user)

    if verify_token_to_send is not None:
        target_email, raw_token = verify_token_to_send
        verify_url = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/verify-email?token={raw_token}"
        await email_sender.send(
            to_email=target_email,
            subject="Verify your new ContentOS email",
            template_name="email_verification",
            token=raw_token,
            action_url=verify_url,
        )

    return _to_safe_user(user)


@router.post("/me/change-password", response_model=MessageResponse)
async def change_password(
    payload: ChangePasswordRequest,
    auth_user: AuthenticatedUser = Depends(require_authenticated_user),
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    user = (await session.execute(select(User).where(User.id == auth_user.user_id))).scalar_one()
    valid, _ = verify_password(user.password_hash, payload.current_password)
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    pw_errors = validate_password_strength(payload.new_password)
    if pw_errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=" ".join(pw_errors),
        )

    user.password_hash = hash_password(payload.new_password)
    now = datetime.now(UTC)
    # Revoke all OTHER sessions and their refresh tokens on password change
    await session.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user.id,
            UserSession.id != auth_user.session_id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now, revoked_reason="password_changed")
    )
    await session.execute(
        update(RefreshTokenRecord)
        .where(
            RefreshTokenRecord.user_id == user.id,
            RefreshTokenRecord.session_id != auth_user.session_id,
            RefreshTokenRecord.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    await record_audit_event(
        session,
        action="user.password_changed",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
        correlation_id=auth_user.correlation_id,
        raw_ip=auth_user.client_ip,
    )
    await session.commit()
    return MessageResponse(message="Password updated successfully.")


@router.get("/me/sessions", response_model=list[UserSessionResponse])
async def list_my_sessions(
    auth_user: AuthenticatedUser = Depends(require_authenticated_user),
    session: AsyncSession = Depends(get_db),
) -> list[UserSessionResponse]:
    now = datetime.now(UTC)
    rows = (
        await session.execute(
            select(UserSession)
            .where(
                UserSession.user_id == auth_user.user_id,
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > now,
            )
            .order_by(desc(UserSession.last_active_at))
        )
    ).scalars().all()
    return [
        UserSessionResponse(
            id=item.id,
            ip_masked=item.ip_masked,
            user_agent=item.user_agent,
            created_at=item.created_at,
            last_active_at=item.last_active_at,
            expires_at=item.expires_at,
            is_current=(item.id == auth_user.session_id),
        )
        for item in rows
    ]


@router.delete("/me/sessions/{session_id}", response_model=MessageResponse)
async def revoke_my_session(
    session_id: uuid.UUID,
    auth_user: AuthenticatedUser = Depends(require_authenticated_user),
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    now = datetime.now(UTC)
    target = (
        await session.execute(
            select(UserSession).where(
                UserSession.id == session_id,
                UserSession.user_id == auth_user.user_id,
                UserSession.revoked_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active session not found.",
        )

    target.revoked_at = now
    target.revoked_reason = "user_revoked_session"
    await session.execute(
        update(RefreshTokenRecord)
        .where(RefreshTokenRecord.session_id == session_id)
        .values(revoked_at=now)
    )
    await record_audit_event(
        session,
        action="auth.session_revoked",
        resource_type="user_session",
        resource_id=str(session_id),
        actor_user_id=auth_user.user_id,
        correlation_id=auth_user.correlation_id,
        raw_ip=auth_user.client_ip,
    )
    await session.commit()
    return MessageResponse(message="Session revoked.")
