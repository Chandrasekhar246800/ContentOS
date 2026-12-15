"""Authentication, registration bootstrap, refresh rotation, and token lifecycle service."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from contentos.core.audit.service import record_audit_event
from contentos.core.auth.schemas import (
    AuthTokenResponse,
    MeResponse,
    OrganizationSummary,
    RegisterRequest,
    RegisterResponse,
    SafeUserInfo,
    WorkspaceSummary,
)
from contentos.core.models import (
    EmailVerification,
    Organization,
    OrganizationMembership,
    PasswordReset,
    RefreshTokenRecord,
    User,
    UserSession,
    Workspace,
    WorkspaceMembership,
)
from contentos.core.permissions.rbac import compute_effective_permissions
from contentos.infra.config import Settings
from contentos.infra.email import EmailSender
from contentos.infra.rate_limiter import RateLimiter
from contentos.infra.rls import set_rls_tenant_context, set_rls_user_context
from contentos.infra.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    normalize_email,
    validate_password_strength,
    verify_password,
)

_SLUG_CLEAN_RE = re.compile(r"[^a-z0-9]+")


def _build_slug(raw_name: str) -> str:
    base = _SLUG_CLEAN_RE.sub("-", raw_name.strip().lower()).strip("-")[:60]
    if not base:
        base = "studio"
    suffix = uuid.uuid4().hex[:6]
    return f"{base}-{suffix}"


def _to_safe_user(user: User) -> SafeUserInfo:
    return SafeUserInfo(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        timezone=user.timezone,
        avatar_url=user.avatar_url,
        is_verified=user.is_verified,
        is_active=user.is_active,
        is_platform_admin=user.is_platform_admin,
        created_at=user.created_at,
    )


async def load_user_organizations(
    session: AsyncSession, *, user_id: uuid.UUID
) -> list[OrganizationSummary]:
    """Load organizations and permitted workspaces for the user under RLS."""
    await set_rls_user_context(session, user_id)
    org_stmt = (
        select(Organization, OrganizationMembership)
        .join(
            OrganizationMembership,
            OrganizationMembership.organization_id == Organization.id,
        )
        .where(
            Organization.deleted_at.is_(None),
            Organization.status == "active",
            OrganizationMembership.user_id == user_id,
            OrganizationMembership.status == "active",
        )
        .order_by(Organization.created_at.asc())
    )
    org_rows = (await session.execute(org_stmt)).all()
    if not org_rows:
        return []

    org_ids = [row[0].id for row in org_rows]
    ws_stmt = (
        select(Workspace, WorkspaceMembership)
        .outerjoin(
            WorkspaceMembership,
            (WorkspaceMembership.workspace_id == Workspace.id)
            & (WorkspaceMembership.user_id == user_id)
            & (WorkspaceMembership.status == "active"),
        )
        .where(
            Workspace.organization_id.in_(org_ids),
            Workspace.deleted_at.is_(None),
            Workspace.status == "active",
        )
        .order_by(Workspace.is_default.desc(), Workspace.created_at.asc())
    )
    # Execute per org; org_owner/org_admin see all workspaces in their org
    ws_by_org: dict[uuid.UUID, list[WorkspaceSummary]] = {oid: [] for oid in org_ids}
    for org, org_mem in org_rows:
        await set_rls_tenant_context(session, organization_id=org.id, user_id=user_id)
        per_org_ws_rows = (
            await session.execute(ws_stmt.where(Workspace.organization_id == org.id))
        ).all()
        for ws, ws_mem in per_org_ws_rows:
            if ws_mem is not None or org_mem.role in ("org_owner", "org_admin"):
                ws_by_org[org.id].append(
                    WorkspaceSummary(
                        id=ws.id,
                        organization_id=ws.organization_id,
                        name=ws.name,
                        slug=ws.slug,
                        timezone=ws.timezone,
                        is_default=ws.is_default,
                        status=ws.status,
                        workspace_role=ws_mem.role if ws_mem is not None else None,
                    )
                )
    # Reset tenant org setting back to user-only scope
    from contentos.infra.rls import clear_rls_tenant_context

    await clear_rls_tenant_context(session)
    await set_rls_user_context(session, user_id)

    return [
        OrganizationSummary(
            id=org.id,
            name=org.name,
            slug=org.slug,
            default_currency=org.default_currency,
            gstin=org.gstin,
            status=org.status,
            org_role=org_mem.role,
            workspaces=ws_by_org.get(org.id, []),
        )
        for org, org_mem in org_rows
    ]


def _pick_default_context(
    organizations: list[OrganizationSummary],
    requested_workspace_id: uuid.UUID | None = None,
) -> tuple[uuid.UUID | None, uuid.UUID | None, list[str]]:
    if not organizations:
        return None, None, []

    if requested_workspace_id is not None:
        for org in organizations:
            for ws in org.workspaces:
                if ws.id == requested_workspace_id:
                    perms = compute_effective_permissions(
                        org_role=org.org_role,
                        workspace_role=ws.workspace_role,
                    )
                    return org.id, ws.id, sorted(p.value for p in perms)

    first_org = organizations[0]
    first_ws = first_org.workspaces[0] if first_org.workspaces else None
    effective = compute_effective_permissions(
        org_role=first_org.org_role,
        workspace_role=first_ws.workspace_role if first_ws else None,
    )
    return first_org.id, first_ws.id if first_ws else None, sorted(p.value for p in effective)


async def register_user(
    session: AsyncSession,
    *,
    payload: RegisterRequest,
    settings: Settings,
    email_sender: EmailSender,
    correlation_id: str | None,
    client_ip: str | None,
) -> RegisterResponse:
    """Atomically register user, initial organization, default workspace, and memberships."""
    email = normalize_email(payload.email)
    pw_errors = validate_password_strength(payload.password)
    if pw_errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=" ".join(pw_errors),
        )

    existing = (
        await session.execute(
            select(User.id).where(User.email == email, User.deleted_at.is_(None))
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Unable to complete registration. "
                "Please sign in or reset your password if you already have an account."
            ),
        )

    now = datetime.now(UTC)
    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    ws_id = uuid.uuid4()
    org_name = (payload.organization_name or f"{payload.full_name.strip()} Studio").strip()
    raw_verify_token = generate_opaque_token()

    user = User(
        id=user_id,
        email=email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        is_active=True,
        is_verified=False,
        is_platform_admin=False,
    )
    session.add(user)
    await session.flush()

    await set_rls_user_context(session, user.id)
    org = Organization(
        id=org_id,
        name=org_name,
        slug=_build_slug(org_name),
        owner_user_id=user.id,
        default_currency="INR",
        status="active",
    )
    session.add(org)
    await session.flush()

    await set_rls_tenant_context(session, organization_id=org.id, user_id=user.id)
    org_mem = OrganizationMembership(
        organization_id=org.id,
        user_id=user.id,
        role="org_owner",
        status="active",
        invited_by=None,
    )
    session.add(org_mem)
    await session.flush()

    ws = Workspace(
        id=ws_id,
        organization_id=org.id,
        name="Main Workspace",
        slug="main",
        timezone="Asia/Kolkata",
        is_default=True,
        status="active",
    )
    session.add(ws)
    await session.flush()

    await set_rls_tenant_context(
        session, organization_id=org.id, workspace_id=ws.id, user_id=user.id
    )
    ws_mem = WorkspaceMembership(
        organization_id=org.id,
        workspace_id=ws.id,
        user_id=user.id,
        role="creator",
        status="active",
        invited_by=None,
    )
    session.add(ws_mem)

    verification = EmailVerification(
        user_id=user.id,
        email=user.email,
        token_hash=hash_token(raw_verify_token),
        expires_at=now + timedelta(minutes=settings.EMAIL_VERIFICATION_EXPIRE_MINUTES),
    )
    session.add(verification)

    await record_audit_event(
        session,
        action="auth.registered",
        resource_type="user",
        resource_id=str(user.id),
        organization_id=org.id,
        actor_user_id=user.id,
        metadata={"default_workspace_id": str(ws.id)},
        correlation_id=correlation_id,
        raw_ip=client_ip,
    )
    await record_audit_event(
        session,
        action="organization.created",
        resource_type="organization",
        resource_id=str(org.id),
        organization_id=org.id,
        actor_user_id=user.id,
        metadata={"slug": org.slug},
        correlation_id=correlation_id,
        raw_ip=client_ip,
    )

    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Unable to complete registration.",
        ) from exc

    await session.refresh(user)
    verify_url = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/verify-email?token={raw_verify_token}"
    await email_sender.send(
        to_email=user.email,
        subject="Verify your ContentOS email",
        template_name="email_verification",
        token=raw_verify_token,
        action_url=verify_url,
    )

    return RegisterResponse(
        message="Registration successful. Please verify your email address.",
        user=_to_safe_user(user),
        organization_id=org.id,
        default_workspace_id=ws.id,
        email_verification_required=settings.EMAIL_VERIFICATION_REQUIRED,
    )


async def login_user(
    session: AsyncSession,
    *,
    email_raw: str,
    password: str,
    settings: Settings,
    rate_limiter: RateLimiter,
    correlation_id: str | None,
    client_ip: str | None,
    user_agent: str | None,
) -> tuple[AuthTokenResponse, str]:
    """Authenticate user, enforce rate limits & verification policy, and create session."""
    email = normalize_email(email_raw)
    rate_bucket = f"login:{client_ip or 'unknown'}:{email}"
    await rate_limiter.check_and_increment(
        bucket=rate_bucket,
        limit=settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS,
        window_seconds=settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
    )
    await rate_limiter.apply_progressive_delay(key_suffix=rate_bucket)

    user = (
        await session.execute(
            select(User).where(User.email == email, User.deleted_at.is_(None))
        )
    ).scalar_one_or_none()

    if user is None:
        await rate_limiter.record_failure(
            key_suffix=rate_bucket, window_seconds=settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS
        )
        await record_audit_event(
            session,
            action="auth.login_failed",
            resource_type="user",
            result="failure",
            metadata={"reason": "invalid_credentials"},
            correlation_id=correlation_id,
            raw_ip=client_ip,
        )
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    valid, rehash = verify_password(user.password_hash, password)
    if not valid:
        await rate_limiter.record_failure(
            key_suffix=rate_bucket, window_seconds=settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS
        )
        await set_rls_user_context(session, user.id)
        await record_audit_event(
            session,
            action="auth.login_failed",
            resource_type="user",
            resource_id=str(user.id),
            actor_user_id=user.id,
            result="failure",
            metadata={"reason": "invalid_credentials"},
            correlation_id=correlation_id,
            raw_ip=client_ip,
        )
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive.",
        )

    if settings.EMAIL_VERIFICATION_REQUIRED and not user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email verification required before signing in.",
        )

    await rate_limiter.clear_failures(key_suffix=rate_bucket)

    now = datetime.now(UTC)
    if rehash:
        user.password_hash = rehash
    user.last_login_at = now

    session_id = uuid.uuid4()
    family_id = uuid.uuid4()
    refresh_expires = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    raw_refresh = generate_opaque_token()

    user_session = UserSession(
        id=session_id,
        user_id=user.id,
        token_family_id=family_id,
        ip_masked=None,  # populated via mask_ip in audit; mask here too:
        user_agent=user_agent[:512] if user_agent else None,
        expires_at=refresh_expires,
        last_active_at=now,
    )
    from contentos.infra.security import mask_ip

    user_session.ip_masked = mask_ip(client_ip)
    session.add(user_session)
    await session.flush()

    refresh_record = RefreshTokenRecord(
        session_id=session_id,
        user_id=user.id,
        token_family_id=family_id,
        token_hash=hash_token(raw_refresh),
        generation=1,
        expires_at=refresh_expires,
    )
    session.add(refresh_record)

    orgs = await load_user_organizations(session, user_id=user.id)
    active_org_id, active_ws_id, perms = _pick_default_context(orgs)
    if active_org_id is not None:
        await set_rls_tenant_context(
            session,
            organization_id=active_org_id,
            workspace_id=active_ws_id,
            user_id=user.id,
        )

    await record_audit_event(
        session,
        action="auth.login_succeeded",
        resource_type="user_session",
        resource_id=str(session_id),
        organization_id=active_org_id,
        actor_user_id=user.id,
        correlation_id=correlation_id,
        raw_ip=client_ip,
    )
    await session.commit()

    access_token = create_access_token(
        user_id=user.id,
        session_id=session_id,
        settings=settings,
        now=now,
    )
    response = AuthTokenResponse(
        access_token=access_token,
        expires_in_seconds=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=_to_safe_user(user),
        organizations=orgs,
        active_organization_id=active_org_id,
        active_workspace_id=active_ws_id,
        effective_permissions=perms,
    )
    return response, raw_refresh


async def rotate_refresh_token(
    session: AsyncSession,
    *,
    raw_refresh_token: str,
    settings: Settings,
    correlation_id: str | None,
    client_ip: str | None,
) -> tuple[AuthTokenResponse, str]:
    """Rotate refresh token atomically and revoke entire family on reuse detection."""
    token_digest = hash_token(raw_refresh_token)
    now = datetime.now(UTC)

    stmt = (
        select(RefreshTokenRecord, UserSession, User)
        .join(UserSession, UserSession.id == RefreshTokenRecord.session_id)
        .join(User, User.id == RefreshTokenRecord.user_id)
        .where(RefreshTokenRecord.token_hash == token_digest)
        .with_for_update()
    )
    row = (await session.execute(stmt)).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token.",
        )

    record: RefreshTokenRecord = row[0]
    user_session: UserSession = row[1]
    user: User = row[2]

    # Reuse detection: if token was already used or revoked, revoke entire family immediately
    if record.used_at is not None or record.revoked_at is not None:
        await session.execute(
            update(UserSession)
            .where(UserSession.token_family_id == record.token_family_id)
            .values(revoked_at=now, revoked_reason="refresh_token_reuse_detected")
        )
        await session.execute(
            update(RefreshTokenRecord)
            .where(RefreshTokenRecord.token_family_id == record.token_family_id)
            .values(revoked_at=now)
        )
        await set_rls_user_context(session, user.id)
        await record_audit_event(
            session,
            action="security.refresh_token_reuse_detected",
            resource_type="user_session",
            resource_id=str(user_session.id),
            actor_user_id=user.id,
            result="denied",
            metadata={"token_family_id": str(record.token_family_id)},
            correlation_id=correlation_id,
            raw_ip=client_ip,
        )
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected. Session revoked.",
        )

    if (
        record.expires_at <= now
        or user_session.revoked_at is not None
        or user_session.expires_at <= now
        or not user.is_active
        or user.deleted_at is not None
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or revoked.",
        )

    record.used_at = now
    user_session.last_active_at = now

    new_raw_refresh = generate_opaque_token()
    next_record = RefreshTokenRecord(
        session_id=user_session.id,
        user_id=user.id,
        token_family_id=record.token_family_id,
        token_hash=hash_token(new_raw_refresh),
        generation=record.generation + 1,
        expires_at=user_session.expires_at,
    )
    session.add(next_record)

    orgs = await load_user_organizations(session, user_id=user.id)
    active_org_id, active_ws_id, perms = _pick_default_context(orgs)
    if active_org_id is not None:
        await set_rls_tenant_context(
            session,
            organization_id=active_org_id,
            workspace_id=active_ws_id,
            user_id=user.id,
        )

    await record_audit_event(
        session,
        action="auth.refresh_rotated",
        resource_type="user_session",
        resource_id=str(user_session.id),
        organization_id=active_org_id,
        actor_user_id=user.id,
        metadata={"generation": next_record.generation},
        correlation_id=correlation_id,
        raw_ip=client_ip,
    )
    await session.commit()

    access_token = create_access_token(
        user_id=user.id,
        session_id=user_session.id,
        settings=settings,
        now=now,
    )
    response = AuthTokenResponse(
        access_token=access_token,
        expires_in_seconds=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=_to_safe_user(user),
        organizations=orgs,
        active_organization_id=active_org_id,
        active_workspace_id=active_ws_id,
        effective_permissions=perms,
    )
    return response, new_raw_refresh


async def revoke_all_user_sessions(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    reason: str,
) -> None:
    """Revoke every active session and refresh token belonging to a user."""
    now = datetime.now(UTC)
    await session.execute(
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now, revoked_reason=reason)
    )
    await session.execute(
        update(RefreshTokenRecord)
        .where(RefreshTokenRecord.user_id == user_id, RefreshTokenRecord.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def build_me_response(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    requested_workspace_id: uuid.UUID | None = None,
) -> MeResponse:
    user = (
        await session.execute(select(User).where(User.id == user_id, User.deleted_at.is_(None)))
    ).scalar_one()
    orgs = await load_user_organizations(session, user_id=user_id)
    active_org_id, active_ws_id, perms = _pick_default_context(
        orgs, requested_workspace_id=requested_workspace_id
    )
    return MeResponse(
        user=_to_safe_user(user),
        organizations=orgs,
        active_organization_id=active_org_id,
        active_workspace_id=active_ws_id,
        effective_permissions=perms,
    )


async def verify_email_token(
    session: AsyncSession,
    *,
    raw_token: str,
    correlation_id: str | None,
    client_ip: str | None,
) -> None:
    """Validate and consume single-use email verification token."""
    now = datetime.now(UTC)
    record = (
        await session.execute(
            select(EmailVerification)
            .where(EmailVerification.token_hash == hash_token(raw_token))
            .with_for_update()
        )
    ).scalar_one_or_none()
    if record is None or record.consumed_at is not None or record.expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification token.",
        )

    user = (await session.execute(select(User).where(User.id == record.user_id))).scalar_one()
    record.consumed_at = now
    user.email = record.email
    user.is_verified = True
    user.email_verified_at = now

    await set_rls_user_context(session, user.id)
    await record_audit_event(
        session,
        action="auth.email_verified",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
        correlation_id=correlation_id,
        raw_ip=client_ip,
    )
    await session.commit()


async def resend_verification_email(
    session: AsyncSession,
    *,
    email_raw: str,
    settings: Settings,
    email_sender: EmailSender,
    rate_limiter: RateLimiter,
    client_ip: str | None,
) -> None:
    """Issue a new verification token if user exists and is unverified (generic response)."""
    email = normalize_email(email_raw)
    await rate_limiter.check_and_increment(
        bucket=f"resend_verify:{client_ip or 'unknown'}:{email}",
        limit=settings.AUTH_TOKEN_RATE_LIMIT_MAX,
        window_seconds=settings.AUTH_TOKEN_RATE_LIMIT_WINDOW_SECONDS,
    )

    user = (
        await session.execute(
            select(User).where(User.email == email, User.deleted_at.is_(None))
        )
    ).scalar_one_or_none()
    if user is None or user.is_verified or not user.is_active:
        return

    raw_token = generate_opaque_token()
    now = datetime.now(UTC)
    session.add(
        EmailVerification(
            user_id=user.id,
            email=user.email,
            token_hash=hash_token(raw_token),
            expires_at=now + timedelta(minutes=settings.EMAIL_VERIFICATION_EXPIRE_MINUTES),
        )
    )
    await session.commit()
    verify_url = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/verify-email?token={raw_token}"
    await email_sender.send(
        to_email=user.email,
        subject="Verify your ContentOS email",
        template_name="email_verification",
        token=raw_token,
        action_url=verify_url,
    )


async def request_password_reset(
    session: AsyncSession,
    *,
    email_raw: str,
    settings: Settings,
    email_sender: EmailSender,
    rate_limiter: RateLimiter,
    correlation_id: str | None,
    client_ip: str | None,
) -> None:
    """Generate single-use password reset token with generic non-enumerating response."""
    email = normalize_email(email_raw)
    await rate_limiter.check_and_increment(
        bucket=f"forgot_pw:{client_ip or 'unknown'}:{email}",
        limit=settings.AUTH_TOKEN_RATE_LIMIT_MAX,
        window_seconds=settings.AUTH_TOKEN_RATE_LIMIT_WINDOW_SECONDS,
    )

    user = (
        await session.execute(
            select(User).where(
                User.email == email,
                User.deleted_at.is_(None),
                User.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if user is None:
        return

    raw_token = generate_opaque_token()
    now = datetime.now(UTC)
    session.add(
        PasswordReset(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=now + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES),
        )
    )
    await set_rls_user_context(session, user.id)
    await record_audit_event(
        session,
        action="auth.password_reset_requested",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
        correlation_id=correlation_id,
        raw_ip=client_ip,
    )
    await session.commit()

    reset_url = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/reset-password?token={raw_token}"
    await email_sender.send(
        to_email=user.email,
        subject="Reset your ContentOS password",
        template_name="password_reset",
        token=raw_token,
        action_url=reset_url,
    )


async def complete_password_reset(
    session: AsyncSession,
    *,
    raw_token: str,
    new_password: str,
    correlation_id: str | None,
    client_ip: str | None,
) -> None:
    """Validate reset token, update Argon2id hash, consume token, and revoke all active sessions."""
    pw_errors = validate_password_strength(new_password)
    if pw_errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=" ".join(pw_errors),
        )

    now = datetime.now(UTC)
    reset_record = (
        await session.execute(
            select(PasswordReset)
            .where(PasswordReset.token_hash == hash_token(raw_token))
            .with_for_update()
        )
    ).scalar_one_or_none()

    if (
        reset_record is None
        or reset_record.consumed_at is not None
        or reset_record.expires_at <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset token.",
        )

    user = (await session.execute(select(User).where(User.id == reset_record.user_id))).scalar_one()
    reset_record.consumed_at = now
    user.password_hash = hash_password(new_password)

    await revoke_all_user_sessions(session, user_id=user.id, reason="password_reset")
    await set_rls_user_context(session, user.id)
    await record_audit_event(
        session,
        action="auth.password_reset_completed",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
        correlation_id=correlation_id,
        raw_ip=client_ip,
    )
    await session.commit()
