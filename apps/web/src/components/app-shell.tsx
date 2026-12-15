"use client";

import { QueryClientContext } from "@tanstack/react-query";
import {
  Building2,
  KeyRound,
  LayoutDashboard,
  LogOut,
  ShieldCheck,
  Sparkles,
  User,
  Users,
  Wand2,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import React, { useContext, useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth-context";

export function AppShell({ children }: { children: React.ReactNode }): React.ReactElement {
  const pathname = usePathname();
  const router = useRouter();
  const {
    loading,
    authenticated,
    user,
    organizations,
    activeOrganizationId,
    activeWorkspaceId,
    selectWorkspace,
    logout,
  } = useAuth();
  const [switchError, setSwitchError] = useState<string | null>(null);
  const [switching, setSwitching] = useState(false);
  const queryClient = useContext(QueryClientContext);

  useEffect(() => {
    if (!loading && !authenticated) {
      const target = pathname && pathname.startsWith("/") ? pathname : "/app";
      router.replace(`/login?next=${encodeURIComponent(target)}`);
    }
  }, [loading, authenticated, pathname, router]);

  if (loading || !authenticated || !user) {
    return (
      <main className="flex min-h-screen items-center justify-center p-6 text-sm text-muted-foreground">
        Verifying authenticated session...
      </main>
    );
  }

  const activeOrg = organizations.find((o) => o.id === activeOrganizationId) ?? organizations[0];
  const workspaces = activeOrg?.workspaces ?? [];

  const handleOrgChange = async (newOrgId: string): Promise<void> => {
    const targetOrg = organizations.find((o) => o.id === newOrgId);
    const targetWs = targetOrg?.workspaces[0];
    if (!targetWs) return;
    setSwitching(true);
    setSwitchError(null);
    try {
      await selectWorkspace(targetWs.id);
      queryClient?.clear();
    } catch (err) {
      setSwitchError(err instanceof Error ? err.message : "Failed to switch organization.");
    } finally {
      setSwitching(false);
    }
  };

  const handleWsChange = async (newWsId: string): Promise<void> => {
    setSwitching(true);
    setSwitchError(null);
    try {
      await selectWorkspace(newWsId);
      queryClient?.clear();
    } catch (err) {
      setSwitchError(err instanceof Error ? err.message : "Failed to switch workspace.");
    } finally {
      setSwitching(false);
    }
  };

  const handleLogout = async (): Promise<void> => {
    await logout();
    queryClient?.clear();
    router.replace("/login");
  };

  const navItems = [
    { href: "/app", label: "Dashboard", icon: LayoutDashboard },
    { href: "/onboarding/welcome", label: "Creator Onboarding", icon: Wand2 },
    { href: "/app/persona", label: "Creator Persona", icon: Sparkles },
    { href: "/app/account/profile", label: "Profile", icon: User },
    { href: "/app/account/organization", label: "Organization", icon: Building2 },
    { href: "/app/account/team", label: "Team Members", icon: Users },
    { href: "/app/account/security", label: "Security", icon: KeyRound },
  ];

  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <aside className="w-full border-b border-border bg-card p-4 md:w-64 md:border-b-0 md:border-r">
        <div className="mb-6 flex items-center justify-between">
          <Link href="/app" className="font-bold tracking-tight">
            ContentOS
          </Link>
          <Badge variant="default">Nightclub</Badge>
        </div>

        <nav className="space-y-1" aria-label="Application navigation">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                  active
                    ? "bg-primary text-primary-foreground"
                    : "text-muted-foreground hover:bg-muted hover:text-foreground"
                }`}
              >
                <Icon className="h-4 w-4" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="mt-8 border-t border-border pt-4">
          <div className="mb-2 flex items-center gap-2 text-xs text-muted-foreground">
            <ShieldCheck className="h-3.5 w-3.5" />
            <span>{activeOrg ? `Org Role: ${activeOrg.org_role}` : "No Org"}</span>
          </div>
          <Button
            variant="outline"
            className="w-full justify-start"
            onClick={() => void handleLogout()}
          >
            <LogOut className="mr-2 h-4 w-4" />
            Logout
          </Button>
        </div>
      </aside>

      <div className="flex flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-card px-6 py-3">
          <div className="flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-1.5 text-xs">
              <span className="text-muted-foreground">Organization:</span>
              <select
                aria-label="Organization switcher"
                value={activeOrg?.id ?? ""}
                disabled={switching || organizations.length === 0}
                onChange={(e) => void handleOrgChange(e.target.value)}
                className="h-8 rounded-md border border-border bg-background px-2 text-xs"
              >
                {organizations.map((org) => (
                  <option key={org.id} value={org.id}>
                    {org.name} ({org.org_role})
                  </option>
                ))}
              </select>
            </label>

            <label className="flex items-center gap-1.5 text-xs">
              <span className="text-muted-foreground">Workspace:</span>
              <select
                aria-label="Workspace switcher"
                value={activeWorkspaceId ?? ""}
                disabled={switching || workspaces.length === 0}
                onChange={(e) => void handleWsChange(e.target.value)}
                className="h-8 rounded-md border border-border bg-background px-2 text-xs"
              >
                {workspaces.map((ws) => (
                  <option key={ws.id} value={ws.id}>
                    {ws.name}
                    {ws.workspace_role ? ` (${ws.workspace_role})` : ""}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="flex items-center gap-3 text-xs">
            <span className="font-medium">{user.full_name}</span>
            <Badge variant={user.is_verified ? "ok" : "warn"}>
              {user.is_verified ? "Verified" : "Unverified"}
            </Badge>
          </div>
        </header>

        {switchError ? (
          <div
            role="alert"
            className="mx-6 mt-4 rounded-md border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive"
          >
            {switchError}
          </div>
        ) : null}

        <main className="flex-1 p-6">{children}</main>
      </div>
    </div>
  );
}
