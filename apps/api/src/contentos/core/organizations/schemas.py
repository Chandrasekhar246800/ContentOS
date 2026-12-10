"""Organization & workspace creation/update schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class CreateOrganizationRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    slug: str | None = Field(default=None, min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")
    default_currency: str = Field(default="INR", min_length=3, max_length=3)
    gstin: str | None = Field(default=None, max_length=20)


class UpdateOrganizationRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    default_currency: str | None = Field(default=None, min_length=3, max_length=3)
    gstin: str | None = Field(default=None, max_length=20)


class OrganizationResponse(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    owner_user_id: uuid.UUID
    default_currency: str
    gstin: str | None
    status: str
    created_at: datetime
    updated_at: datetime


class CreateWorkspaceRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    slug: str | None = Field(default=None, min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")
    timezone: str = Field(default="Asia/Kolkata", min_length=2, max_length=64)


class WorkspaceResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    slug: str
    timezone: str
    is_default: bool
    status: str
    created_at: datetime
    updated_at: datetime


class FinanceAccessCheckResponse(BaseModel):
    organization_id: uuid.UUID
    finance_access: bool
    org_role: str
    workspace_role: str | None
