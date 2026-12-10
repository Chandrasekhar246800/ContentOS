"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  ApiClientError,
  apiRequest,
  type InvitationResponse,
  type OrganizationMemberResponse,
} from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";

export default function TeamMembersPage(): React.ReactElement {
  const { user, organizations, activeOrganizationId, hasPermission, tenantEpoch } = useAuth();
  const [members, setMembers] = useState<OrganizationMemberResponse[]>([]);
  const [invitations, setInvitations] = useState<InvitationResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const [inviteOpen, setInviteOpen] = useState(false);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteOrgRole, setInviteOrgRole] = useState<"member" | "finance_manager" | "org_admin">(
    "member"
  );
  const [inviteWorkspaceId, setInviteWorkspaceId] = useState("");
  const [inviteWsRole, setInviteWsRole] = useState<"creator" | "manager" | "viewer">("creator");

  const canReadTeam = hasPermission("team:read");
  const canInvite = hasPermission("team:invite");
  const canManageRoles = hasPermission("team:manage_roles");
  const canRevoke = hasPermission("team:revoke");

  const activeOrg = organizations.find((o) => o.id === activeOrganizationId);
  const orgWorkspaces = useMemo(() => activeOrg?.workspaces ?? [], [activeOrg]);

  useEffect(() => {
    if (!inviteWorkspaceId && orgWorkspaces[0]) {
      setInviteWorkspaceId(orgWorkspaces[0].id);
    }
  }, [orgWorkspaces, inviteWorkspaceId]);

  const loadTeam = useCallback(async () => {
    if (!activeOrganizationId || !canReadTeam) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [memberData, inviteData] = await Promise.all([
        apiRequest<OrganizationMemberResponse[]>(
          `/api/v1/organizations/${activeOrganizationId}/members`
        ),
        apiRequest<InvitationResponse[]>(
          `/api/v1/organizations/${activeOrganizationId}/invitations`
        ),
      ]);
      setMembers(memberData);
      setInvitations(inviteData);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load team data.");
    } finally {
      setLoading(false);
    }
  }, [activeOrganizationId, canReadTeam]);

  useEffect(() => {
    void loadTeam();
  }, [loadTeam, tenantEpoch]);

  const handleSendInvite = async (e: React.FormEvent): Promise<void> => {
    e.preventDefault();
    if (!activeOrganizationId || !inviteWorkspaceId) return;
    setError(null);
    setFeedback(null);
    try {
      await apiRequest<InvitationResponse>(
        `/api/v1/organizations/${activeOrganizationId}/invitations`,
        {
          method: "POST",
          body: JSON.stringify({
            email: inviteEmail.trim(),
            organization_role: inviteOrgRole,
            workspace_assignments: [{ workspace_id: inviteWorkspaceId, role: inviteWsRole }],
          }),
        }
      );
      setInviteEmail("");
      setInviteOpen(false);
      setFeedback("Invitation created.");
      await loadTeam();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to send invitation.");
    }
  };

  const handleRoleChange = async (
    targetUserId: string,
    newRole: "org_owner" | "org_admin" | "finance_manager" | "member"
  ): Promise<void> => {
    if (!activeOrganizationId) return;
    setError(null);
    setFeedback(null);
    try {
      await apiRequest(`/api/v1/organizations/${activeOrganizationId}/members/${targetUserId}`, {
        method: "PATCH",
        body: JSON.stringify({ org_role: newRole }),
      });
      setFeedback("Member role updated.");
      await loadTeam();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to update role.");
    }
  };

  const handleRevokeMember = async (targetUserId: string): Promise<void> => {
    if (!activeOrganizationId) return;
    setError(null);
    setFeedback(null);
    try {
      await apiRequest(`/api/v1/organizations/${activeOrganizationId}/members/${targetUserId}`, {
        method: "DELETE",
      });
      setFeedback("Member access revoked.");
      await loadTeam();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to revoke member.");
    }
  };

  const handleResendInvite = async (invitationId: string): Promise<void> => {
    if (!activeOrganizationId) return;
    setError(null);
    try {
      await apiRequest(
        `/api/v1/organizations/${activeOrganizationId}/invitations/${invitationId}/resend`,
        { method: "POST" }
      );
      setFeedback("Invitation resent.");
      await loadTeam();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to resend invitation.");
    }
  };

  const handleRevokeInvite = async (invitationId: string): Promise<void> => {
    if (!activeOrganizationId) return;
    setError(null);
    try {
      await apiRequest(
        `/api/v1/organizations/${activeOrganizationId}/invitations/${invitationId}`,
        { method: "DELETE" }
      );
      setFeedback("Invitation revoked.");
      await loadTeam();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to revoke invitation.");
    }
  };

  if (!canReadTeam) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Access Restricted</CardTitle>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          Viewing team members requires the <code>team:read</code> permission.
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Team Members &amp; Invitations</h1>
          <p className="text-sm text-muted-foreground">
            Manage organization roles and workspace-scoped permissions.
          </p>
        </div>
        {canInvite ? (
          <Button onClick={() => setInviteOpen((prev) => !prev)}>
            {inviteOpen ? "Close Invite Form" : "Invite Member"}
          </Button>
        ) : null}
      </div>

      {feedback ? (
        <div className="rounded-md border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs">
          {feedback}
        </div>
      ) : null}
      {error ? (
        <div
          role="alert"
          className="rounded-md border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive"
        >
          {error}
        </div>
      ) : null}

      {inviteOpen && canInvite ? (
        <Card>
          <CardHeader>
            <CardTitle>Invite Team Member</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={(e) => void handleSendInvite(e)} className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1">
                <Label htmlFor="invite_email">Email</Label>
                <Input
                  id="invite_email"
                  type="email"
                  required
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="invite_org_role">Organization Role</Label>
                <select
                  id="invite_org_role"
                  value={inviteOrgRole}
                  onChange={(e) =>
                    setInviteOrgRole(
                      e.target.value as "member" | "finance_manager" | "org_admin"
                    )
                  }
                  className="h-9 w-full rounded-md border border-border bg-background px-2 text-sm"
                >
                  <option value="member">member (workspace-scoped)</option>
                  <option value="finance_manager">finance_manager</option>
                  <option value="org_admin">org_admin</option>
                </select>
              </div>
              <div className="space-y-1">
                <Label htmlFor="invite_ws">Workspace Assignment</Label>
                <select
                  id="invite_ws"
                  value={inviteWorkspaceId}
                  onChange={(e) => setInviteWorkspaceId(e.target.value)}
                  className="h-9 w-full rounded-md border border-border bg-background px-2 text-sm"
                >
                  {orgWorkspaces.map((ws) => (
                    <option key={ws.id} value={ws.id}>
                      {ws.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1">
                <Label htmlFor="invite_ws_role">Workspace Role</Label>
                <select
                  id="invite_ws_role"
                  value={inviteWsRole}
                  onChange={(e) =>
                    setInviteWsRole(e.target.value as "creator" | "manager" | "viewer")
                  }
                  className="h-9 w-full rounded-md border border-border bg-background px-2 text-sm"
                >
                  <option value="creator">creator</option>
                  <option value="manager">manager</option>
                  <option value="viewer">viewer</option>
                </select>
              </div>
              <div className="flex gap-2 sm:col-span-2">
                <Button type="submit">Send Invitation</Button>
                <Button type="button" variant="outline" onClick={() => setInviteOpen(false)}>
                  Cancel
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Members</CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          {loading ? (
            <p className="text-sm text-muted-foreground">Loading team members...</p>
          ) : (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-border text-xs text-muted-foreground">
                <tr>
                  <th className="py-2 pr-3">Name</th>
                  <th className="py-2 pr-3">Email</th>
                  <th className="py-2 pr-3">Org Role</th>
                  <th className="py-2 pr-3">Workspace Scope</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {members.map((m) => {
                  const isSelf = m.user_id === user?.id;
                  return (
                    <tr key={m.user_id}>
                      <td className="py-2.5 pr-3 font-medium">{m.full_name}</td>
                      <td className="py-2.5 pr-3 text-xs">{m.email}</td>
                      <td className="py-2.5 pr-3">
                        {canManageRoles && !isSelf && m.org_role !== "org_owner" ? (
                          <select
                            aria-label={`Role for ${m.email}`}
                            value={m.org_role}
                            onChange={(e) =>
                              void handleRoleChange(
                                m.user_id,
                                e.target.value as "org_admin" | "finance_manager" | "member"
                              )
                            }
                            className="h-8 rounded border border-border bg-background px-2 text-xs"
                          >
                            <option value="member">member</option>
                            <option value="finance_manager">finance_manager</option>
                            <option value="org_admin">org_admin</option>
                          </select>
                        ) : (
                          <Badge variant="default">{m.org_role}</Badge>
                        )}
                      </td>
                      <td className="py-2.5 pr-3 text-xs">
                        {m.workspaces.length > 0
                          ? m.workspaces.map((w) => `${w.workspace_name} (${w.role})`).join(", ")
                          : "Organization-wide"}
                      </td>
                      <td className="py-2.5 pr-3">
                        <Badge variant={m.status === "active" ? "ok" : "warn"}>{m.status}</Badge>
                      </td>
                      <td className="py-2.5">
                        {canRevoke && !isSelf && m.org_role !== "org_owner" ? (
                          <Button
                            variant="outline"
                            onClick={() => void handleRevokeMember(m.user_id)}
                          >
                            Remove
                          </Button>
                        ) : (
                          <span className="text-xs text-muted-foreground">—</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Invitations</CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          {invitations.length === 0 ? (
            <p className="text-xs text-muted-foreground">No invitations yet.</p>
          ) : (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-border text-xs text-muted-foreground">
                <tr>
                  <th className="py-2 pr-3">Email</th>
                  <th className="py-2 pr-3">Org Role</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Expires</th>
                  <th className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {invitations.map((inv) => (
                  <tr key={inv.id}>
                    <td className="py-2.5 pr-3">{inv.email}</td>
                    <td className="py-2.5 pr-3">{inv.organization_role}</td>
                    <td className="py-2.5 pr-3">
                      <Badge variant={inv.status === "pending" ? "warn" : "default"}>
                        {inv.status}
                      </Badge>
                    </td>
                    <td className="py-2.5 pr-3 text-xs">
                      {new Date(inv.expires_at).toLocaleDateString()}
                    </td>
                    <td className="flex gap-2 py-2.5">
                      {canInvite && inv.status === "pending" ? (
                        <>
                          <Button
                            variant="outline"
                            onClick={() => void handleResendInvite(inv.id)}
                          >
                            Resend
                          </Button>
                          <Button
                            variant="outline"
                            onClick={() => void handleRevokeInvite(inv.id)}
                          >
                            Revoke
                          </Button>
                        </>
                      ) : (
                        <span className="text-xs text-muted-foreground">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
