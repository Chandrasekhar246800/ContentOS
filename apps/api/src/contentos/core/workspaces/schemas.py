"""Workspace management and active-selection schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field

from contentos.core.organizations.schemas import OrganizationResponse, WorkspaceResponse


class UpdateWorkspaceRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    timezone: str | None = Field(default=None, min_length=2, max_length=64)
    status: str | None = Field(default=None, pattern=r"^(active|archived)$")


class SelectWorkspaceResponse(BaseModel):
    organization: OrganizationResponse
    workspace: WorkspaceResponse
    org_role: str
    workspace_role: str | None
    effective_permissions: list[str]
