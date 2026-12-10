"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import React, { useCallback, useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  ApiClientError,
  apiRequest,
  type AuditLogListResponse,
  type MessageResponse,
  type UserSessionResponse,
} from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";

const changePwSchema = z
  .object({
    current_password: z.string().min(1, "Current password is required."),
    new_password: z
      .string()
      .min(12, "Password must be at least 12 characters.")
      .regex(/[A-Z]/, "Must include uppercase letter.")
      .regex(/[a-z]/, "Must include lowercase letter.")
      .regex(/[0-9]/, "Must include digit.")
      .regex(/[^A-Za-z0-9\s]/, "Must include special character."),
    confirm_password: z.string().min(1, "Confirm your new password."),
  })
  .refine((d) => d.new_password === d.confirm_password, {
    message: "Passwords do not match.",
    path: ["confirm_password"],
  });

type ChangePwValues = z.infer<typeof changePwSchema>;

export default function SecuritySettingsPage(): React.ReactElement {
  const { activeOrganizationId, hasPermission, logoutAll, tenantEpoch } = useAuth();
  const [sessions, setSessions] = useState<UserSessionResponse[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogListResponse | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const canReadAudit = hasPermission("audit:read");

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<ChangePwValues>({ resolver: zodResolver(changePwSchema) });

  const loadSecurityData = useCallback(async () => {
    setError(null);
    try {
      const sessionRows = await apiRequest<UserSessionResponse[]>("/api/v1/users/me/sessions");
      setSessions(sessionRows);
      if (activeOrganizationId && canReadAudit) {
        const logs = await apiRequest<AuditLogListResponse>(
          `/api/v1/organizations/${activeOrganizationId}/audit-logs?limit=20`
        );
        setAuditLogs(logs);
      } else {
        setAuditLogs(null);
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load security data.");
    }
  }, [activeOrganizationId, canReadAudit]);

  useEffect(() => {
    void loadSecurityData();
  }, [loadSecurityData, tenantEpoch]);

  const onChangePassword = async (values: ChangePwValues): Promise<void> => {
    setMessage(null);
    setError(null);
    try {
      const res = await apiRequest<MessageResponse>("/api/v1/users/me/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: values.current_password,
          new_password: values.new_password,
        }),
      });
      reset();
      setMessage(res.message);
      await loadSecurityData();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not update password.");
    }
  };

  const handleRevokeSession = async (sessionId: string): Promise<void> => {
    setError(null);
    try {
      await apiRequest(`/api/v1/users/me/sessions/${sessionId}`, { method: "DELETE" });
      setMessage("Session revoked.");
      await loadSecurityData();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to revoke session.");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight">Security Settings</h1>
        <p className="text-sm text-muted-foreground">
          Manage your password, active sessions, and organization security audit trail.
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

      <Card className="max-w-xl">
        <CardHeader>
          <CardTitle>Change Password</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={(e) => void handleSubmit(onChangePassword)(e)} className="space-y-3" noValidate>
            <div className="space-y-1">
              <Label htmlFor="current_password">Current password</Label>
              <Input id="current_password" type="password" {...register("current_password")} />
              {errors.current_password ? (
                <p className="text-xs text-destructive">{errors.current_password.message}</p>
              ) : null}
            </div>
            <div className="space-y-1">
              <Label htmlFor="new_password">New password</Label>
              <Input id="new_password" type="password" {...register("new_password")} />
              {errors.new_password ? (
                <p className="text-xs text-destructive">{errors.new_password.message}</p>
              ) : null}
            </div>
            <div className="space-y-1">
              <Label htmlFor="confirm_password">Confirm new password</Label>
              <Input id="confirm_password" type="password" {...register("confirm_password")} />
              {errors.confirm_password ? (
                <p className="text-xs text-destructive">{errors.confirm_password.message}</p>
              ) : null}
            </div>
            <Button type="submit" disabled={isSubmitting}>
              {isSubmitting ? "Updating..." : "Update Password"}
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between space-y-0">
          <CardTitle>Active Sessions</CardTitle>
          <Button variant="outline" onClick={() => void logoutAll()}>
            Revoke All Sessions
          </Button>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-border text-xs text-muted-foreground">
              <tr>
                <th className="py-2 pr-3">Device / Agent</th>
                <th className="py-2 pr-3">Masked IP</th>
                <th className="py-2 pr-3">Last Active</th>
                <th className="py-2 pr-3">Expires</th>
                <th className="py-2">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {sessions.map((s) => (
                <tr key={s.id}>
                  <td className="py-2.5 pr-3 text-xs">
                    <div className="flex items-center gap-2">
                      <span className="max-w-xs truncate">{s.user_agent ?? "Browser Session"}</span>
                      {s.is_current ? <Badge variant="ok">Current</Badge> : null}
                    </div>
                  </td>
                  <td className="py-2.5 pr-3 text-xs">{s.ip_masked ?? "N/A"}</td>
                  <td className="py-2.5 pr-3 text-xs">
                    {new Date(s.last_active_at).toLocaleString()}
                  </td>
                  <td className="py-2.5 pr-3 text-xs">
                    {new Date(s.expires_at).toLocaleDateString()}
                  </td>
                  <td className="py-2.5">
                    {!s.is_current ? (
                      <Button variant="outline" onClick={() => void handleRevokeSession(s.id)}>
                        Revoke
                      </Button>
                    ) : (
                      <span className="text-xs text-muted-foreground">Active</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      {canReadAudit ? (
        <Card>
          <CardHeader>
            <CardTitle>Organization Audit Log</CardTitle>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            {auditLogs && auditLogs.items.length > 0 ? (
              <table className="w-full text-left text-sm">
                <thead className="border-b border-border text-xs text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-3">Timestamp</th>
                    <th className="py-2 pr-3">Actor</th>
                    <th className="py-2 pr-3">Action</th>
                    <th className="py-2 pr-3">Resource</th>
                    <th className="py-2">Result</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {auditLogs.items.map((item) => (
                    <tr key={item.id}>
                      <td className="py-2 pr-3 text-xs">
                        {new Date(item.created_at).toLocaleString()}
                      </td>
                      <td className="py-2 pr-3 text-xs">{item.actor_email ?? "System"}</td>
                      <td className="py-2 pr-3 font-mono text-xs">{item.action}</td>
                      <td className="py-2 pr-3 text-xs">{item.resource_type}</td>
                      <td className="py-2">
                        <Badge variant={item.result === "success" ? "ok" : "error"}>
                          {item.result}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="text-xs text-muted-foreground">No audit events recorded yet.</p>
            )}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
