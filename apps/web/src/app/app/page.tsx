"use client";

import Link from "next/link";
import React from "react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/lib/auth-context";

export default function AppDashboardPage(): React.ReactElement {
  const { user, organizations, activeOrganizationId, activeWorkspaceId, effectivePermissions } =
    useAuth();
  const activeOrg = organizations.find((o) => o.id === activeOrganizationId);
  const activeWs = activeOrg?.workspaces.find((w) => w.id === activeWorkspaceId);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight">Workspace Overview</h1>
        <p className="text-sm text-muted-foreground">
          Authenticated multi-tenant context verified by backend RBAC and PostgreSQL FORCE RLS.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Account</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1 text-sm">
            <div className="font-medium">{user?.full_name}</div>
            <div className="text-xs text-muted-foreground">{user?.email}</div>
            <Link href="/app/account/profile" className="mt-2 inline-block text-xs underline">
              Manage profile
            </Link>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Active Organization</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1 text-sm">
            <div className="font-medium">{activeOrg?.name ?? "None selected"}</div>
            <div className="text-xs text-muted-foreground">
              Role: {activeOrg?.org_role ?? "N/A"} | Slug: {activeOrg?.slug ?? "N/A"}
            </div>
            <Link href="/app/account/organization" className="mt-2 inline-block text-xs underline">
              Organization settings
            </Link>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Active Workspace</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1 text-sm">
            <div className="font-medium">{activeWs?.name ?? "None selected"}</div>
            <div className="text-xs text-muted-foreground">
              Workspace Role: {activeWs?.workspace_role ?? "Org Admin Scope"}
            </div>
            <Link href="/app/account/team" className="mt-2 inline-block text-xs underline">
              Manage team
            </Link>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Effective Permissions</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-1.5">
          {effectivePermissions.map((perm) => (
            <Badge key={perm} variant="default">
              {perm}
            </Badge>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
