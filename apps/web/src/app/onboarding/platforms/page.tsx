"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2, Plus, Trash2, Upload } from "lucide-react";
import React, { useEffect, useState } from "react";
import { OnboardingShell, StepFooterNav } from "@/components/onboarding-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  ONBOARDING_PROGRESS_QUERY_KEY,
  useOnboardingProgressQuery,
  useOnboardingStepPersistence,
} from "@/hooks/use-onboarding";
import {
  getPlatformEligibility,
  type ManualAnalyticsImportSummary,
  uploadManualAnalytics,
} from "@/lib/api-client";
import { PLATFORMS } from "@/lib/onboarding-schemas";

interface CompetitorDraft {
  name: string;
  platform: (typeof PLATFORMS)[number];
  handle_or_url: string;
  notes?: string | null;
}

export default function PlatformsStepPage(): React.ReactElement {
  const queryClient = useQueryClient();
  const { progress } = useOnboardingProgressQuery();
  const { autosaveState, saveError, saveAndContinue } = useOnboardingStepPersistence();

  const eligibilityQuery = useQuery({
    queryKey: ["platform-eligibility"],
    queryFn: getPlatformEligibility,
  });

  const savedPlatforms = (progress?.step_payloads?.["platforms"] ?? {}) as {
    competitors?: CompetitorDraft[];
    manual_import_summary?: ManualAnalyticsImportSummary | null;
  };

  const [competitors, setCompetitors] = useState<CompetitorDraft[]>(
    savedPlatforms.competitors ?? []
  );
  const [importSummary, setImportSummary] = useState<ManualAnalyticsImportSummary | null>(
    (progress?.manual_import_baseline as ManualAnalyticsImportSummary | null | undefined) ??
      savedPlatforms.manual_import_summary ??
      null
  );
  const [compName, setCompName] = useState("");
  const [compPlatform, setCompPlatform] = useState<(typeof PLATFORMS)[number]>("youtube");
  const [compHandle, setCompHandle] = useState("");
  const [uploadError, setUploadError] = useState<string | null>(null);

  useEffect(() => {
    if (progress?.step_payloads?.["platforms"]) {
      const p = progress.step_payloads["platforms"] as {
        competitors?: CompetitorDraft[];
        manual_import_summary?: ManualAnalyticsImportSummary | null;
      };
      if (p.competitors) setCompetitors(p.competitors);
      if (p.manual_import_summary) setImportSummary(p.manual_import_summary);
    }
    if (progress?.manual_import_baseline) {
      setImportSummary(progress.manual_import_baseline as unknown as ManualAnalyticsImportSummary);
    }
  }, [progress]);

  const uploadMutation = useMutation({
    mutationFn: uploadManualAnalytics,
    onSuccess: async (summary) => {
      setUploadError(null);
      setImportSummary(summary);
      await queryClient.invalidateQueries({ queryKey: ONBOARDING_PROGRESS_QUERY_KEY });
    },
    onError: (err) => {
      setUploadError(err instanceof Error ? err.message : "Failed to parse uploaded analytics file.");
    },
  });

  function addCompetitor(): void {
    if (!compName.trim() || !compHandle.trim()) return;
    setCompetitors((prev) => [
      ...prev,
      {
        name: compName.trim(),
        platform: compPlatform,
        handle_or_url: compHandle.trim(),
        notes: null,
      },
    ]);
    setCompName("");
    setCompHandle("");
  }

  async function handleContinue(): Promise<void> {
    await saveAndContinue(
      "platforms",
      {
        youtube_connection_mode: importSummary ? "manual_import_only" : "not_connected",
        instagram_connection_mode: "not_connected",
        competitors,
        manual_import_summary: importSummary,
      },
      "/onboarding/goals"
    );
  }

  return (
    <OnboardingShell
      currentStepNumber={6}
      title="Platform Connections, Manual Baseline & Inspirations"
      subtitle="Official social OAuth connectors arrive in Content Discovery (Phase 2). Upload optional CSV/JSON analytics safely without connecting external credentials."
      autosaveState={autosaveState}
      lastSavedAt={progress?.last_saved_at}
      completedSteps={progress?.completed_steps ?? []}
    >
      <div className="grid gap-4 md:grid-cols-2">
        {(eligibilityQuery.data ?? []).map((item) => (
          <Card key={item.platform}>
            <CardHeader>
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="text-base capitalize">{item.platform} Connector</CardTitle>
                <Badge variant="default">Not Connected (Phase 2 OAuth)</Badge>
              </div>
            </CardHeader>
            <CardContent className="space-y-2 text-xs text-muted-foreground">
              <p>{item.eligibility_note}</p>
              <ul className="list-disc space-y-1 pl-4">
                {item.supported_in_current_phase.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            </CardContent>
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Upload className="h-4 w-4" />
            Manual Analytics Baseline Upload (CSV / JSON, max 2 MB)
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <input
              type="file"
              aria-label="Upload CSV or JSON analytics"
              accept=".csv,.json,text/csv,application/json"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) {
                  void uploadMutation.mutateAsync(file);
                }
              }}
              className="text-sm"
            />
            {uploadMutation.isPending && (
              <span className="text-xs text-muted-foreground">Validating upload...</span>
            )}
          </div>

          {uploadError && (
            <div
              role="alert"
              className="flex items-center gap-2 rounded-md border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-700"
            >
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{uploadError}</span>
            </div>
          )}

          {importSummary && (
            <div className="space-y-3 rounded-lg border border-border bg-muted/30 p-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="flex items-center gap-1.5 font-semibold text-foreground">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  Observed Baseline Imported: {importSummary.file_name} ({importSummary.row_count} rows)
                </span>
                <Badge variant="default">Observed Data Only</Badge>
              </div>

              <div>
                <span className="font-medium">Column Mapping: </span>
                {Object.entries(importSummary.column_mapping).map(([canon, col]) => (
                  <Badge key={canon} variant="default" className="mr-1.5">
                    {canon} ← {col}
                  </Badge>
                ))}
              </div>

              <div className="grid gap-2 sm:grid-cols-4">
                <div>Views: {importSummary.observed_totals.views ?? "Unavailable"}</div>
                <div>Avg Views: {importSummary.observed_totals.avg_views ?? "Unavailable"}</div>
                <div>Likes: {importSummary.observed_totals.likes ?? "Unavailable"}</div>
                <div>Comments: {importSummary.observed_totals.comments ?? "Unavailable"}</div>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Competitors &amp; Inspirations</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-2 md:grid-cols-[1fr_140px_1fr_auto]">
            <input
              type="text"
              value={compName}
              onChange={(e) => setCompName(e.target.value)}
              placeholder="Creator or channel name"
              aria-label="Inspiration creator name"
              className="flex h-9 rounded-md border border-input bg-background px-3 py-1 text-sm"
            />
            <select
              value={compPlatform}
              onChange={(e) => setCompPlatform(e.target.value as (typeof PLATFORMS)[number])}
              aria-label="Inspiration platform"
              className="flex h-9 rounded-md border border-input bg-background px-3 py-1 text-sm"
            >
              {PLATFORMS.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
            <input
              type="text"
              value={compHandle}
              onChange={(e) => setCompHandle(e.target.value)}
              placeholder="@handle or channel URL"
              aria-label="Inspiration handle or URL"
              className="flex h-9 rounded-md border border-input bg-background px-3 py-1 text-sm"
            />
            <Button
              type="button"
              variant="outline"
              onClick={addCompetitor}
              disabled={!compName.trim() || !compHandle.trim()}
            >
              <Plus className="mr-1 h-4 w-4" />
              Add
            </Button>
          </div>

          {competitors.length > 0 ? (
            <ul className="space-y-2 text-sm">
              {competitors.map((comp, idx) => (
                <li
                  key={`${comp.handle_or_url}-${idx}`}
                  className="flex items-center justify-between rounded-md border border-border px-3 py-2"
                >
                  <div>
                    <span className="font-medium">{comp.name}</span>{" "}
                    <Badge variant="default" className="ml-1">
                      {comp.platform}
                    </Badge>
                    <div className="text-xs text-muted-foreground">{comp.handle_or_url}</div>
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    aria-label={`Remove ${comp.name}`}
                    onClick={() =>
                      setCompetitors((prev) => prev.filter((_, itemIdx) => itemIdx !== idx))
                    }
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs text-muted-foreground">
              Optional: add creators you admire so future positioning compares your differentiation fairly.
            </p>
          )}

          {saveError && (
            <p role="alert" className="text-xs font-medium text-red-600">
              {saveError}
            </p>
          )}

          <StepFooterNav
            backHref="/onboarding/content-preferences"
            onNext={() => void handleContinue()}
            submitting={autosaveState === "saving"}
          />
        </CardContent>
      </Card>
    </OnboardingShell>
  );
}
