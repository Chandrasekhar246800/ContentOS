"""Pydantic schemas for authentication, session tokens, verification, and password reset."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    organization_name: str | None = Field(default=None, min_length=2, max_length=200)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=16, max_length=512)


class ResendVerificationRequest(BaseModel):
    email: EmailStr


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=16, max_length=512)
    new_password: str = Field(min_length=12, max_length=128)


class MessageResponse(BaseModel):
    message: str


class WorkspaceSummary(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    slug: str
    timezone: str
    is_default: bool
    status: str
    workspace_role: str | None


class OrganizationSummary(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    default_currency: str
    gstin: str | None
    status: str
    org_role: str
    workspaces: list[WorkspaceSummary]


class SafeUserInfo(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str
    timezone: str
    avatar_url: str | None
    is_verified: bool
    is_active: bool
    is_platform_admin: bool
    created_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_seconds: int
    user: SafeUserInfo
    organizations: list[OrganizationSummary]
    active_organization_id: uuid.UUID | None
    active_workspace_id: uuid.UUID | None
    effective_permissions: list[str]


class RegisterResponse(BaseModel):
    message: str
    user: SafeUserInfo
    organization_id: uuid.UUID
    default_workspace_id: uuid.UUID
    email_verification_required: bool


class MeResponse(BaseModel):
    user: SafeUserInfo
    organizations: list[OrganizationSummary]
    active_organization_id: uuid.UUID | None
    active_workspace_id: uuid.UUID | None
    effective_permissions: list[str]


class DevMailboxMessageResponse(BaseModel):
    to_email: str
    subject: str
    template_name: str
    token: str | None
    action_url: str | None
    sent_at: str
