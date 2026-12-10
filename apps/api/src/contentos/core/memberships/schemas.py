"""Team membership schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class WorkspaceAssignmentInput(BaseModel):
    workspace_id: uuid.UUID
    role: Literal["creator", "manager", "viewer"]


class WorkspaceMemberRoleResponse(BaseModel):
    workspace_id: uuid.UUID
    workspace_name: str
    role: str
    status: str


class OrganizationMemberResponse(BaseModel):
    user_id: uuid.UUID
    full_name: str
    email: str
    org_role: str
    status: str
    joined_at: datetime
    workspaces: list[WorkspaceMemberRoleResponse]


class UpdateMemberRoleRequest(BaseModel):
    org_role: Literal["org_owner", "org_admin", "finance_manager", "member"] | None = None
    status: Literal["active", "suspended"] | None = None
    workspace_assignments: list[WorkspaceAssignmentInput] = Field(default_factory=list)
