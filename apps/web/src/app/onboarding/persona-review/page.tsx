"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Lock, Pencil, Sparkles, Unlock } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import React, { useMemo, useState } from "react";
import { OnboardingShell, StepFooterNav } from "@/components/onboarding-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ONBOARDING_PROGRESS_QUERY_KEY, useOnboardingProgressQuery } from "@/hooks/use-onboarding";
import { completeOnboarding, getPersonaPreview } from "@/lib/api-client";

const SECTION_EDIT_LINKS: Array<{ key: string; label: string; editHref: string }> = [
  { key: "identity_data", label: "Identity", editHref: "/onboarding/creator-info" },
  { key: "niche_data", label: "Niche & Restrictions", editHref: "/onboarding/niche" },
  { key: "audience_data", label: "Audience", editHref: "/onboarding/audience" },
  { key: "style_data", label: "Content Style", editHref: "/onboarding/content-preferences" },
  {
    key: "personality_data",
    label: "Storytelling & Personality",
    editHref: "/onboarding/content-preferences",
  },
  {
    key: "constraints_data",
    label: "Production Capacity",
    editHref: "/onboarding/content-preferences",
  },
  { key: "goals_data", label: "Goals", editHref: "/onboarding/goals" },
  { key: "competitors_data", label: "Competitors & Inspirations", editHref: "/onboarding/platforms" },
];

export default function PersonaReviewPage(): React.ReactElement {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { progress } = useOnboardingProgressQuery();

  const previewQuery = useQuery({
    queryKey: ["persona-preview"],
    queryFn: getPersonaPreview,
    retry: 0,
  });

  const [lockedFields, setLockedFields] = useState<string[]>([
    "niche_data.topics_to_avoid",
    "identity_data.primary_language",
  ]);
  const [useAiSummary, setUseAiSummary] = useState(false);
  const [activateError, setActivateError] = useState<string | null>(null);
  const idempotencyKey = useMemo(
    () => `onboarding-complete-${progress?.session_id ?? "session"}`,
    [progress?.session_id]
  );

  const completeMutation = useMutation({
    mutationFn: completeOnboarding,
    onSuccess: async (res) => {
      await queryClient.invalidateQueries({ queryKey: ONBOARDING_PROGRESS_QUERY_KEY });
      queryClient.setQueryData(["active-persona"], res.persona);
      queryClient.setQueryData(["last-onboarding-completion"], res);
      router.push("/onboarding/complete");
    },
    onError: (err) => {
      setActivateError(
        err instanceof Error ? err.message : "Failed to activate persona. Please review required fields."
      );
    },
  });

  function toggleLock(fieldPath: string): void {
    setLockedFields((prev) =>
      prev.includes(fieldPath) ? prev.filter((f) => f !== fieldPath) : [...prev, fieldPath]
    );
  }

  const preview = previewQuery.data;

  return (
    <OnboardingShell
      currentStepNumber={8}
      title="Persona Review & Activation"
      subtitle="Verify your compiled Creator Persona across all sections, lock fields that AI must never overwrite, and activate Persona v1."
      lastSavedAt={progress?.last_saved_at}
      completedSteps={progress?.completed_steps ?? []}
    >
      {previewQuery.isLoading && (
        <Card>
          <CardContent className="p-6 text-sm text-muted-foreground">
            Compiling deterministic Persona preview...
          </CardContent>
        </Card>
      )}

      {previewQuery.isError && (
        <Card>
          <CardContent className="space-y-3 p-6">
            <p role="alert" className="text-sm font-medium text-red-600">
              {previewQuery.error instanceof Error
                ? previewQuery.error.message
                : "Onboarding steps are incomplete. Complete earlier steps before reviewing Persona v1."}
            </p>
            <Link
              href="/onboarding/creator-info"
              className="inline-flex h-9 items-center rounded-md border border-border px-4 text-sm font-medium hover:bg-muted"
            >
              Return to Creator Info
            </Link>
          </CardContent>
        </Card>
      )}

      {preview && (
        <div className="space-y-5">
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <CardTitle>Compiled Positioning Summary</CardTitle>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => toggleLock("summary_text")}
                >
                  {lockedFields.includes("summary_text") ? (
                    <>
                      <Lock className="mr-1.5 h-3.5 w-3.5" />
                      Summary Locked
                    </>
                  ) : (
                    <>
                      <Unlock className="mr-1.5 h-3.5 w-3.5" />
                      Lock Summary
                    </>
                  )}
                </Button>
              </div>
            </CardHeader>
            <CardContent className="space-y-3">
              <p className="text-sm leading-relaxed">{String(preview.summary_text ?? "")}</p>
              <label className="flex items-center gap-2 text-xs text-muted-foreground">
                <input
                  type="checkbox"
                  checked={useAiSummary}
                  onChange={(e) => setUseAiSummary(e.target.checked)}
                />
                <span>
                  Attempt optional local Ollama summary polish (if offline, activates deterministically with zero paid cloud fallback)
                </span>
              </label>
            </CardContent>
          </Card>

          <div className="grid gap-4 md:grid-cols-2">
            {SECTION_EDIT_LINKS.map((sec) => {
              const isLocked = lockedFields.includes(sec.key);
              const rawData = (preview[sec.key] ?? {}) as Record<string, unknown>;
              return (
                <Card key={sec.key}>
                  <CardHeader>
                    <div className="flex items-center justify-between gap-2">
                      <CardTitle className="text-base">{sec.label}</CardTitle>
                      <div className="flex items-center gap-1.5">
                        <Button
                          type="button"
                          variant="outline"
                          onClick={() => toggleLock(sec.key)}
                          aria-label={isLocked ? `Unlock ${sec.label}` : `Lock ${sec.label}`}
                        >
                          {isLocked ? (
                            <>
                              <Lock className="mr-1 h-3.5 w-3.5 text-amber-600" />
                              Locked
                            </>
                          ) : (
                            <>
                              <Unlock className="mr-1 h-3.5 w-3.5" />
                              Lock
                            </>
                          )}
                        </Button>
                        <Link
                          href={sec.editHref}
                          className="inline-flex h-8 items-center rounded-md border border-border px-2.5 text-xs font-medium hover:bg-muted"
                        >
                          <Pencil className="mr-1 h-3 w-3" />
                          Edit
                        </Link>
                      </div>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-1.5 text-xs">
                    {Object.entries(rawData).map(([k, v]) => (
                      <div key={k} className="flex flex-wrap justify-between gap-2 border-b border-border/50 py-1 last:border-b-0">
                        <span className="font-medium text-muted-foreground">{k}</span>
                        <span className="max-w-[65%] break-words text-right text-foreground">
                          {Array.isArray(v)
                            ? v.map((item) => (typeof item === "object" ? JSON.stringify(item) : String(item))).join(", ") || "None"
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

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Protected Locks Summary</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-1.5">
              {lockedFields.length > 0 ? (
                lockedFields.map((path) => (
                  <Badge key={path} variant="default">
                    <Lock className="mr-1 h-3 w-3" />
                    {path}
                  </Badge>
                ))
              ) : (
                <span className="text-xs text-muted-foreground">No fields locked yet.</span>
              )}
            </CardContent>
          </Card>

          {activateError && (
            <p role="alert" className="text-xs font-medium text-red-600">
              {activateError}
            </p>
          )}

          <StepFooterNav
            backHref="/onboarding/goals"
            onNext={() =>
              void completeMutation.mutateAsync({
                idempotency_key: idempotencyKey,
                locked_fields: lockedFields,
                use_ai_summary: useAiSummary,
              })
            }
            nextLabel={
              completeMutation.isPending ? "Activating Persona v1..." : "Approve and Activate Persona"
            }
            submitting={completeMutation.isPending}
          />
          <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <Sparkles className="h-3.5 w-3.5" />
            <span>Idempotent activation creates immutable PersonaVersion v1.</span>
          </div>
        </div>
      )}
    </OnboardingShell>
  );
}
