"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, History, Lock, Pencil, Sparkles, Unlock } from "lucide-react";
import Link from "next/link";
import React, { useState } from "react";
import { AppShell } from "@/components/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  type AIRefinementPreviewResponse,
  ApiClientError,
  approveAIRefinement,
  getActivePersona,
  getLocalAIStatus,
  lockPersonaFields,
  requestAIRefinementPreview,
  unlockPersonaFields,
} from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";

const PERSONA_SECTIONS = [
  { key: "identity_data", label: "Identity" },
  { key: "niche_data", label: "Niche & Hard Restrictions" },
  { key: "audience_data", label: "Audience" },
  { key: "style_data", label: "Content Styles" },
  { key: "personality_data", label: "Creator Personality" },
  { key: "constraints_data", label: "Production Constraints" },
  { key: "goals_data", label: "Growth Goals" },
  { key: "competitors_data", label: "Competitors & Platform Status" },
] as const;

export default function PersonaOverviewPage(): React.ReactElement {
  const queryClient = useQueryClient();
  const { hasPermission } = useAuth();
  const canEdit = hasPermission("persona:write");
  const canLock = hasPermission("persona:lock");
  const canRefine = hasPermission("persona:ai_refine");

  const personaQuery = useQuery({
    queryKey: ["active-persona"],
    queryFn: getActivePersona,
    retry: 0,
  });

  const aiStatusQuery = useQuery({
    queryKey: ["local-ai-status"],
    queryFn: getLocalAIStatus,
    retry: 0,
  });

  const [aiPreview, setAiPreview] = useState<AIRefinementPreviewResponse | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  const lockMutation = useMutation({
    mutationFn: lockPersonaFields,
    onSuccess: (updated) => {
      queryClient.setQueryData(["active-persona"], updated);
      setStatusMessage("Updated locked fields.");
    },
  });

  const unlockMutation = useMutation({
    mutationFn: unlockPersonaFields,
    onSuccess: (updated) => {
      queryClient.setQueryData(["active-persona"], updated);
      setStatusMessage("Unlocked requested fields.");
    },
  });

  const aiPreviewMutation = useMutation({
    mutationFn: requestAIRefinementPreview,
    onSuccess: (preview) => {
      setAiPreview(preview);
    },
  });

  const approveAiMutation = useMutation({
    mutationFn: approveAIRefinement,
    onSuccess: async (updated) => {
      queryClient.setQueryData(["active-persona"], updated);
      setAiPreview(null);
      setStatusMessage(`Activated AI-refined Persona v${updated.active_version.version_number}.`);
      await queryClient.invalidateQueries({ queryKey: ["persona-history"] });
    },
  });

  const notOnboarded =
    personaQuery.error instanceof ApiClientError && personaQuery.error.status === 404;
  const persona = personaQuery.data;
  const activeVersion = persona?.active_version;

  function applyApprovedProposal(preview: AIRefinementPreviewResponse): void {
    const grouped: Record<string, Record<string, unknown>> = {};
    for (const change of preview.proposed_changes ?? []) {
      if (change.section === "summary") continue;
      const parts = change.field_path.split(".", 2);
      const section = parts[0];
      const field = parts[1];
      if (!section || !field) continue;
      const sectionBucket = grouped[section] ?? {};
      sectionBucket[field] = change.new_value;
      grouped[section] = sectionBucket;
    }
    void approveAiMutation.mutateAsync({
      summary_text: preview.summary_text ?? undefined,
      proposed_updates: grouped,
      change_summary: `Approved AI refinement (${preview.model_name})`,
      telemetry: preview.telemetry as Record<string, unknown>,
    });
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold tracking-tight">Creator Persona Intelligence</h1>
            <p className="text-sm text-muted-foreground">
              Manage your active versioned persona, enforce field-level override locks, and review optional local Ollama refinements.
            </p>
          </div>
          {persona && (
            <div className="flex flex-wrap items-center gap-2">
              {canEdit && (
                <Link
                  href="/app/persona/edit"
                  className="inline-flex h-9 items-center rounded-md border border-border bg-background px-3 text-sm font-medium hover:bg-muted"
                >
                  <Pencil className="mr-1.5 h-4 w-4" />
                  Edit Persona
                </Link>
              )}
              <Link
                href="/app/persona/history"
                className="inline-flex h-9 items-center rounded-md border border-border bg-background px-3 text-sm font-medium hover:bg-muted"
              >
                <History className="mr-1.5 h-4 w-4" />
                Version History
              </Link>
              {canRefine && (
                <Button
                  type="button"
                  onClick={() => void aiPreviewMutation.mutateAsync()}
                  disabled={aiPreviewMutation.isPending}
                >
                  <Sparkles className="mr-1.5 h-4 w-4" />
                  {aiPreviewMutation.isPending ? "Querying Local Ollama..." : "AI Refine Preview"}
                </Button>
              )}
            </div>
          )}
        </div>

        {statusMessage && (
          <div className="rounded-md border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
            {statusMessage}
          </div>
        )}

        {aiStatusQuery.data && (
          <Card>
            <CardContent className="flex flex-wrap items-center justify-between gap-2 p-4 text-xs">
              <div className="flex items-center gap-2">
                <Badge variant="default">
                  Local Ollama: {aiStatusQuery.data.reachable ? "Online" : "Offline"}
                </Badge>
                <span className="text-muted-foreground">
                  Cloud AI Fallback: Disabled ({String(aiStatusQuery.data.cloud_ai_enabled)})
                </span>
              </div>
              <span className="text-muted-foreground">
                Installed models: {(aiStatusQuery.data.installed_models ?? []).length}
              </span>
            </CardContent>
          </Card>
        )}

        {personaQuery.isLoading && (
          <p className="text-sm text-muted-foreground">Loading active creator persona...</p>
        )}

        {notOnboarded && (
          <Card>
            <CardHeader>
              <CardTitle>No Active Persona Yet</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-sm text-muted-foreground">
              <p>Complete the Creator Onboarding wizard to generate Persona v1 in this workspace.</p>
              <Link
                href="/onboarding/welcome"
                className="inline-flex h-9 items-center rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground"
              >
                Start Creator Onboarding
              </Link>
            </CardContent>
          </Card>
        )}

        {aiPreview && (
          <Card className="border-primary">
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <CardTitle className="text-base">
                  Local Ollama Refinement Preview ({aiPreview.model_name})
                </CardTitle>
                <Button type="button" variant="outline" onClick={() => setAiPreview(null)}>
                  Close
                </Button>
              </div>
            </CardHeader>
            <CardContent className="space-y-4 text-sm">
              {!aiPreview.available ? (
                <div className="flex items-center gap-2 rounded-md border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
                  <AlertCircle className="h-4 w-4 shrink-0" />
                  <span>{aiPreview.fallback_notice}</span>
                </div>
              ) : (
                <>
                  {(aiPreview.ignored_locked_fields ?? []).length > 0 && (
                    <div className="rounded-md border border-border bg-muted/40 p-3 text-xs">
                      Locked fields preserved untouched:{" "}
                      <strong>{(aiPreview.ignored_locked_fields ?? []).join(", ")}</strong>
                    </div>
                  )}

                  {(aiPreview.proposed_changes ?? []).length === 0 ? (
                    <p className="text-xs text-muted-foreground">
                      No unlocked field changes proposed; locked fields remain protected.
                    </p>
                  ) : (
                    <div className="space-y-2">
                      {(aiPreview.proposed_changes ?? []).map((diff) => (
                        <div key={diff.field_path} className="rounded border border-border p-3 text-xs">
                          <div className="font-semibold">{diff.field_path}</div>
                          <div className="mt-1 text-red-700">- {JSON.stringify(diff.old_value)}</div>
                          <div className="text-emerald-700">+ {JSON.stringify(diff.new_value)}</div>
                        </div>
                      ))}
                    </div>
                  )}

                  {(aiPreview.proposed_changes ?? []).length > 0 && canRefine && (
                    <Button
                      type="button"
                      onClick={() => applyApprovedProposal(aiPreview)}
                      disabled={approveAiMutation.isPending}
                    >
                      {approveAiMutation.isPending
                        ? "Activating AI_REFINED Version..."
                        : "Approve & Create New Version"}
                    </Button>
                  )}
                </>
              )}
            </CardContent>
          </Card>
        )}

        {persona && activeVersion && (
          <div className="space-y-5">
            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <CardTitle>Active Persona v{activeVersion.version_number}</CardTitle>
                    <Badge variant="default">{activeVersion.source_reason}</Badge>
                    <Badge variant="default">Embedding: {activeVersion.embedding_status}</Badge>
                  </div>
                  {canLock && (
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() =>
                        persona.locked_fields.includes("summary_text")
                          ? void unlockMutation.mutateAsync(["summary_text"])
                          : void lockMutation.mutateAsync(["summary_text"])
                      }
                    >
                      {persona.locked_fields.includes("summary_text") ? (
                        <>
                          <Lock className="mr-1.5 h-3.5 w-3.5 text-amber-600" />
                          Summary Locked
                        </>
                      ) : (
                        <>
                          <Unlock className="mr-1.5 h-3.5 w-3.5" />
                          Lock Summary
                        </>
                      )}
                    </Button>
                  )}
                </div>
              </CardHeader>
              <CardContent className="space-y-2 text-sm">
                <p>{activeVersion.summary_text}</p>
                <div className="flex flex-wrap gap-1.5 pt-1">
                  <span className="text-xs text-muted-foreground">Locked overrides:</span>
                  {persona.locked_fields.length > 0 ? (
                    persona.locked_fields.map((field) => (
                      <Badge key={field} variant="default">
                        <Lock className="mr-1 h-3 w-3" />
                        {field}
                      </Badge>
                    ))
                  ) : (
                    <span className="text-xs text-muted-foreground">None</span>
                  )}
                </div>
              </CardContent>
            </Card>

            <div className="grid gap-4 md:grid-cols-2">
              {PERSONA_SECTIONS.map((sec) => {
                const sectionData = (activeVersion[sec.key] ?? {}) as Record<string, unknown>;
                const isLocked = persona.locked_fields.includes(sec.key);
                return (
                  <Card key={sec.key}>
                    <CardHeader>
                      <div className="flex items-center justify-between gap-2">
                        <CardTitle className="text-base">{sec.label}</CardTitle>
                        {canLock && (
                          <Button
                            type="button"
                            variant="outline"
                            aria-label={isLocked ? `Unlock ${sec.label}` : `Lock ${sec.label}`}
                            onClick={() =>
                              isLocked
                                ? void unlockMutation.mutateAsync([sec.key])
                                : void lockMutation.mutateAsync([sec.key])
                            }
                          >
                            {isLocked ? (
                              <>
                                <Lock className="mr-1 h-3.5 w-3.5 text-amber-600" />
                                Locked
                              </>
                            ) : (
                              <>
                                <Unlock className="mr-1 h-3.5 w-3.5" />
                                Lock Section
                              </>
                            )}
                          </Button>
                        )}
                      </div>
                    </CardHeader>
                    <CardContent className="space-y-1.5 text-xs">
                      {Object.entries(sectionData).map(([k, v]) => (
                        <div
                          key={k}
                          className="flex flex-wrap justify-between gap-2 border-b border-border/50 py-1 last:border-b-0"
                        >
                          <span className="font-medium text-muted-foreground">{k}</span>
                          <span className="max-w-[65%] break-words text-right">
                            {Array.isArray(v)
                              ? v.map((i) => (typeof i === "object" ? JSON.stringify(i) : String(i))).join(", ") || "None"
                              : typeof v === "object" && v !== null
                              ? JSON.stringify(v)
                              : String(v ?? "—")}
                          </span>
                        </div>
                      ))}
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
