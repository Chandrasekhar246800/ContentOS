"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import React from "react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiClientError, getActivePersona, getOnboardingProgress } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";

export default function AppDashboardPage(): React.ReactElement {
  const { user, organizations, activeOrganizationId, activeWorkspaceId, effectivePermissions } =
    useAuth();
  const activeOrg = organizations.find((o) => o.id === activeOrganizationId);
  const activeWs = activeOrg?.workspaces.find((w) => w.id === activeWorkspaceId);

  const personaQuery = useQuery({
    queryKey: ["active-persona"],
    queryFn: getActivePersona,
    retry: 0,
  });

  const progressQuery = useQuery({
    queryKey: ["onboarding-progress"],
    queryFn: getOnboardingProgress,
    retry: (count, err) => {
      if (err instanceof ApiClientError && err.status === 404) return false;
      return count < 1;
    },
  });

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
          <CardTitle>Creator Onboarding &amp; Persona Status</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center justify-between gap-4 text-sm">
          {personaQuery.data ? (
            <>
              <div className="space-y-1">
                <div className="flex items-center gap-2 font-medium">
                  <span>Active Persona v{personaQuery.data.active_version.version_number}</span>
                  <Badge variant="default">{personaQuery.data.active_version.source_reason}</Badge>
                </div>
                <p className="text-xs text-muted-foreground">
                  {personaQuery.data.active_version.summary_text}
                </p>
              </div>
              <Link
                href="/app/persona"
                className="inline-flex h-9 items-center rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground"
              >
                Open Persona Workspace
              </Link>
            </>
          ) : (
            <>
              <div className="space-y-1">
                <div className="font-medium">
                  {progressQuery.data
                    ? `Onboarding In Progress (Step ${progressQuery.data.current_step} of 9)`
                    : "Creator Onboarding Not Started"}
                </div>
                <p className="text-xs text-muted-foreground">
                  Complete the 9-step onboarding flow to compile your immutable Creator Persona v1.
                </p>
              </div>
              <Link
                href="/onboarding/welcome"
                className="inline-flex h-9 items-center rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground"
              >
                {progressQuery.data ? "Resume Onboarding" : "Start Onboarding"}
              </Link>
            </>
          )}
        </CardContent>
      </Card>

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
