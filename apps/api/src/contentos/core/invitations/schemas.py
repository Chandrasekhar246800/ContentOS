"""Team invitation schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from contentos.core.memberships.schemas import WorkspaceAssignmentInput


class CreateInvitationRequest(BaseModel):
    email: EmailStr
    organization_role: Literal["org_admin", "finance_manager", "member"] = "member"
    workspace_assignments: list[WorkspaceAssignmentInput] = Field(min_length=1)


class AcceptInvitationRequest(BaseModel):
    token: str = Field(min_length=16, max_length=512)


class InvitationResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    email: str
    organization_role: str
    workspace_assignments: list[WorkspaceAssignmentInput]
    status: str
    expires_at: datetime
    created_at: datetime


class AcceptInvitationResponse(BaseModel):
    message: str
    organization_id: uuid.UUID
    organization_role: str
    workspace_ids: list[uuid.UUID]
