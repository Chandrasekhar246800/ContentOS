"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  ApiClientError,
  apiRequest,
  type OrganizationResponse,
  type WorkspaceResponse,
} from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";

export default function OrganizationSettingsPage(): React.ReactElement {
  const { activeOrganizationId, hasPermission, reloadMe, tenantEpoch } = useAuth();
  const [org, setOrg] = useState<OrganizationResponse | null>(null);
  const [workspaces, setWorkspaces] = useState<WorkspaceResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const [orgName, setOrgName] = useState("");
  const [currency, setCurrency] = useState("INR");
  const [gstin, setGstin] = useState("");

  const [newWsName, setNewWsName] = useState("");
  const [newWsTimezone, setNewWsTimezone] = useState("Asia/Kolkata");

  const canUpdateOrg = hasPermission("organization:update");
  const canCreateWs = hasPermission("workspace:create");

  const loadData = useCallback(async () => {
    if (!activeOrganizationId) return;
    setLoading(true);
    setError(null);
    try {
      const [orgData, wsData] = await Promise.all([
        apiRequest<OrganizationResponse>(`/api/v1/organizations/${activeOrganizationId}`),
        apiRequest<WorkspaceResponse[]>(
          `/api/v1/organizations/${activeOrganizationId}/workspaces`
        ),
      ]);
      setOrg(orgData);
      setOrgName(orgData.name);
      setCurrency(orgData.default_currency);
      setGstin(orgData.gstin ?? "");
      setWorkspaces(wsData);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load organization.");
    } finally {
      setLoading(false);
    }
  }, [activeOrganizationId]);

  useEffect(() => {
    void loadData();
  }, [loadData, tenantEpoch]);

  const handleUpdateOrg = async (e: React.FormEvent): Promise<void> => {
    e.preventDefault();
    if (!activeOrganizationId) return;
    setError(null);
    setMessage(null);
    try {
      await apiRequest<OrganizationResponse>(`/api/v1/organizations/${activeOrganizationId}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: orgName,
          default_currency: currency,
          gstin: gstin.trim() || "",
        }),
      });
      await Promise.all([loadData(), reloadMe()]);
      setMessage("Organization updated.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to update organization.");
    }
  };

  const handleCreateWorkspace = async (e: React.FormEvent): Promise<void> => {
    e.preventDefault();
    if (!activeOrganizationId || !newWsName.trim()) return;
    setError(null);
    setMessage(null);
    try {
      await apiRequest<WorkspaceResponse>(
        `/api/v1/organizations/${activeOrganizationId}/workspaces`,
        {
          method: "POST",
          body: JSON.stringify({
            name: newWsName.trim(),
            timezone: newWsTimezone.trim() || "Asia/Kolkata",
          }),
        }
      );
      setNewWsName("");
      await Promise.all([loadData(), reloadMe()]);
      setMessage("Workspace created.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to create workspace.");
    }
  };

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight">Organization Settings</h1>
        <p className="text-sm text-muted-foreground">
          Manage organization identity, default currency, GSTIN, and workspaces.
        </p>
      </div>

      {message ? (
        <div className="rounded-md border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs">
          {message}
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

      <Card>
        <CardHeader>
          <CardTitle>Organization Profile</CardTitle>
        </CardHeader>
        <CardContent>
          {loading ? (
            <p className="text-sm text-muted-foreground">Loading organization details...</p>
          ) : org ? (
            <form onSubmit={(e) => void handleUpdateOrg(e)} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1">
                  <Label htmlFor="org_name">Organization Name</Label>
                  <Input
                    id="org_name"
                    value={orgName}
                    disabled={!canUpdateOrg}
                    onChange={(e) => setOrgName(e.target.value)}
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="org_slug">Slug (Immutable)</Label>
                  <Input id="org_slug" value={org.slug} disabled />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="org_currency">Default Currency</Label>
                  <Input
                    id="org_currency"
                    maxLength={3}
                    value={currency}
                    disabled={!canUpdateOrg}
                    onChange={(e) => setCurrency(e.target.value.toUpperCase())}
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="org_gstin">GSTIN (Optional)</Label>
                  <Input
                    id="org_gstin"
                    value={gstin}
                    disabled={!canUpdateOrg}
                    onChange={(e) => setGstin(e.target.value.toUpperCase())}
                  />
                </div>
              </div>

              {canUpdateOrg ? (
                <Button type="submit">Save Organization</Button>
              ) : (
                <p className="text-xs text-muted-foreground">
                  Read-only: requires organization:update permission.
                </p>
              )}
            </form>
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Workspaces</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="divide-y divide-border rounded-md border border-border">
            {workspaces.map((ws) => (
              <div key={ws.id} className="flex items-center justify-between p-3 text-sm">
                <div>
                  <div className="font-medium">{ws.name}</div>
                  <div className="text-xs text-muted-foreground">
                    {ws.slug} • {ws.timezone}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  {ws.is_default ? <Badge variant="default">Default</Badge> : null}
                  <Badge variant="ok">{ws.status}</Badge>
                </div>
              </div>
            ))}
          </div>

          {canCreateWs ? (
            <form
              onSubmit={(e) => void handleCreateWorkspace(e)}
              className="flex flex-wrap items-end gap-3 border-t border-border pt-4"
            >
              <div className="min-w-[200px] flex-1 space-y-1">
                <Label htmlFor="new_ws_name">New Workspace Name</Label>
                <Input
                  id="new_ws_name"
                  value={newWsName}
                  onChange={(e) => setNewWsName(e.target.value)}
                  placeholder="Creator Brand B"
                />
              </div>
              <div className="w-48 space-y-1">
                <Label htmlFor="new_ws_tz">Timezone</Label>
                <Input
                  id="new_ws_tz"
                  value={newWsTimezone}
                  onChange={(e) => setNewWsTimezone(e.target.value)}
                />
              </div>
              <Button type="submit" disabled={!newWsName.trim()}>
                Create Workspace
              </Button>
            </form>
          ) : null}
        </CardContent>
      </Card>
    </div>
  );
}
