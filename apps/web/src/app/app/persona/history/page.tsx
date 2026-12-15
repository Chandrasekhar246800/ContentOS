"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, GitCompare, RotateCcw } from "lucide-react";
import Link from "next/link";
import React, { useEffect, useMemo, useState } from "react";
import { AppShell } from "@/components/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  comparePersonaVersions,
  getActivePersona,
  getPersonaHistory,
  rollbackPersona,
} from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";

export default function PersonaHistoryPage(): React.ReactElement {
  const queryClient = useQueryClient();
  const { hasPermission } = useAuth();
  const canRollback = hasPermission("persona:rollback");

  const activeQuery = useQuery({
    queryKey: ["active-persona"],
    queryFn: getActivePersona,
    retry: 0,
  });

  const historyQuery = useQuery({
    queryKey: ["persona-history"],
    queryFn: getPersonaHistory,
    retry: 0,
  });

  const versions = useMemo(() => historyQuery.data ?? [], [historyQuery.data]);
  const [fromVer, setFromVer] = useState<number>(1);
  const [toVer, setToVer] = useState<number>(1);
  const [confirmRollbackVer, setConfirmRollbackVer] = useState<number | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    const first = versions[0];
    const second = versions[1];
    if (first && second) {
      setToVer(first.version_number);
      setFromVer(second.version_number);
    } else if (first) {
      setToVer(first.version_number);
      setFromVer(first.version_number);
    }
  }, [versions]);

  const compareQuery = useQuery({
    queryKey: ["persona-compare", fromVer, toVer],
    queryFn: () => comparePersonaVersions(fromVer, toVer),
    enabled: versions.length >= 1 && fromVer >= 1 && toVer >= 1,
  });

  const rollbackMutation = useMutation({
    mutationFn: rollbackPersona,
    onSuccess: async (updated) => {
      queryClient.setQueryData(["active-persona"], updated);
      setConfirmRollbackVer(null);
      setNotice(
        `Created new Persona v${updated.active_version.version_number} from rollback while preserving locked fields.`
      );
      await queryClient.invalidateQueries({ queryKey: ["persona-history"] });
    },
  });

  const activeVerNum = activeQuery.data?.active_version.version_number;

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-xl font-bold tracking-tight">Persona Version History &amp; Diff</h1>
            <p className="text-sm text-muted-foreground">
              Every edit, approved AI refinement, and rollback creates an immutable snapshot without overwriting prior history.
            </p>
          </div>
          <Link
            href="/app/persona"
            className="inline-flex h-9 items-center rounded-md border border-border px-3 text-sm font-medium hover:bg-muted"
          >
            <ArrowLeft className="mr-1.5 h-4 w-4" />
            Back to Persona Overview
          </Link>
        </div>

        {notice && (
          <div className="rounded-md border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
            {notice}
          </div>
        )}

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <GitCompare className="h-4 w-4" />
              Compare Two Versions
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-wrap items-center gap-3 text-sm">
              <label className="flex items-center gap-2">
                <span>From:</span>
                <select
                  aria-label="Compare from version"
                  value={fromVer}
                  onChange={(e) => setFromVer(Number(e.target.value))}
                  className="h-8 rounded border border-input bg-background px-2 text-xs"
                >
                  {versions.map((v) => (
                    <option key={v.id} value={v.version_number}>
                      v{v.version_number} ({v.source_reason})
                    </option>
                  ))}
                </select>
              </label>

              <label className="flex items-center gap-2">
                <span>To:</span>
                <select
                  aria-label="Compare to version"
                  value={toVer}
                  onChange={(e) => setToVer(Number(e.target.value))}
                  className="h-8 rounded border border-input bg-background px-2 text-xs"
                >
                  {versions.map((v) => (
                    <option key={v.id} value={v.version_number}>
                      v{v.version_number} ({v.source_reason})
                    </option>
                  ))}
                </select>
              </label>
            </div>

            {compareQuery.data && (
              <div className="space-y-2">
                {compareQuery.data.changes.length === 0 ? (
                  <p className="text-xs text-muted-foreground">No field differences between v{fromVer} and v{toVer}.</p>
                ) : (
                  compareQuery.data.changes.map((diff) => (
                    <div key={diff.field_path} className="rounded border border-border p-3 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold">{diff.field_path}</span>
                        {diff.locked_currently && <Badge variant="default">Locked Override</Badge>}
                      </div>
                      <div className="mt-1 text-red-700">- {JSON.stringify(diff.old_value)}</div>
                      <div className="text-emerald-700">+ {JSON.stringify(diff.new_value)}</div>
                    </div>
                  ))
                )}
              </div>
            )}
          </CardContent>
        </Card>

        {confirmRollbackVer !== null && (
          <Card className="border-amber-400">
            <CardHeader>
              <CardTitle className="text-base">
                Confirm Rollback to Persona v{confirmRollbackVer}
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <p className="text-xs text-muted-foreground">
                Restoring v{confirmRollbackVer} creates a NEW immutable ROLLBACK version and preserves all currently locked fields.
              </p>
              <div className="flex gap-2">
                <Button
                  type="button"
                  onClick={() =>
                    void rollbackMutation.mutateAsync({
                      target_version_number: confirmRollbackVer,
                    })
                  }
                  disabled={rollbackMutation.isPending}
                >
                  {rollbackMutation.isPending ? "Rolling Back..." : `Confirm Restore v${confirmRollbackVer}`}
                </Button>
                <Button type="button" variant="outline" onClick={() => setConfirmRollbackVer(null)}>
                  Cancel
                </Button>
              </div>
            </CardContent>
          </Card>
        )}

        <Card>
          <CardHeader>
            <CardTitle className="text-base">Immutable Version Timeline</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {versions.map((ver) => {
              const isCurrent = ver.version_number === activeVerNum;
              return (
                <div
                  key={ver.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border p-4 text-sm"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold">Version v{ver.version_number}</span>
                      <Badge variant="default">{ver.source_reason}</Badge>
                      {isCurrent && <Badge variant="default">Active</Badge>}
                      <Badge variant="default">Embedding: {ver.embedding_status}</Badge>
                    </div>
                    <p className="text-xs text-muted-foreground">
                      {ver.change_summary ?? "No change note"} —{" "}
                      {new Date(ver.created_at).toLocaleString()}
                    </p>
                  </div>

                  {!isCurrent && canRollback && (
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => setConfirmRollbackVer(ver.version_number)}
                    >
                      <RotateCcw className="mr-1.5 h-3.5 w-3.5" />
                      Restore v{ver.version_number}
                    </Button>
                  )}
                </div>
              );
            })}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
