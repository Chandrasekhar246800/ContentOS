"use client";

import { ArrowRight, Clock, ShieldCheck, Sparkles } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import React from "react";
import { OnboardingShell } from "@/components/onboarding-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  getResumeRoute,
  useOnboardingProgressQuery,
  useOnboardingStepPersistence,
} from "@/hooks/use-onboarding";
import { useAuth } from "@/lib/auth-context";

export default function OnboardingWelcomePage(): React.ReactElement {
  const router = useRouter();
  const { user } = useAuth();
  const { progress, isLoading, notStarted } = useOnboardingProgressQuery();
  const { startMutation, saveError } = useOnboardingStepPersistence();

  const hasSavedProgress = !notStarted && Boolean(progress) && (progress?.completed_steps.length ?? 0) > 0;
  const resumeHref = getResumeRoute(progress);

  async function handleStartSetup(): Promise<void> {
    await startMutation.mutateAsync(user?.full_name ?? null);
    router.push("/onboarding/creator-info");
  }

  return (
    <OnboardingShell
      currentStepNumber={1}
      title="Welcome to ContentOS Creator Onboarding"
      subtitle="Build a structured, versioned creator persona that keeps you in control of voice, niche, and exclusions."
      lastSavedAt={progress?.last_saved_at}
      completedSteps={progress?.completed_steps ?? []}
    >
      <div className="grid gap-4 md:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Clock className="h-4 w-4 text-primary" />
              5–7 Minutes
            </CardTitle>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            Eight structured categories with automatic server-side persistence. Leave anytime and resume seamlessly.
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Sparkles className="h-4 w-4 text-primary" />
              Deterministic First
            </CardTitle>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            Your answers deterministically compile into Persona v1 with optional local Ollama refinement.
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <ShieldCheck className="h-4 w-4 text-primary" />
              Strict Override Locks
            </CardTitle>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            Lock specific niche rules, voice tone, or excluded topics so AI suggestions never overwrite them.
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>How the Persona Engine Works</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4 text-sm text-muted-foreground">
          <ol className="list-decimal space-y-2 pl-5">
            <li>Capture creator identity, languages, geographies, and active platforms.</li>
            <li>Define niche focus, expertise, and hard topic exclusions.</li>
            <li>Map target audience segments, problems, and desired outcomes.</li>
            <li>Rank content styles, define creator personality, and set realistic production capacity.</li>
            <li>Review honest platform eligibility status, upload optional CSV/JSON analytics, and set growth goals.</li>
            <li>Inspect your compiled Persona preview, lock protected fields, and activate Persona v1.</li>
          </ol>

          {saveError && (
            <p role="alert" className="text-xs font-medium text-red-600">
              {saveError}
            </p>
          )}

          <div className="flex flex-wrap items-center gap-3 pt-2">
            {hasSavedProgress && progress ? (
              <>
                <Button
                  type="button"
                  onClick={() => router.push(resumeHref)}
                  disabled={isLoading}
                >
                  Resume Onboarding (Step {progress.current_step})
                  <ArrowRight className="ml-2 h-4 w-4" />
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => void handleStartSetup()}
                  disabled={startMutation.isPending}
                >
                  Review from Creator Info
                </Button>
              </>
            ) : (
              <Button
                type="button"
                onClick={() => void handleStartSetup()}
                disabled={isLoading || startMutation.isPending}
              >
                {startMutation.isPending ? "Initializing..." : "Start Setup"}
                <ArrowRight className="ml-2 h-4 w-4" />
              </Button>
            )}

            <Link
              href="/app"
              className="inline-flex h-9 items-center rounded-md border border-border px-4 text-sm font-medium hover:bg-muted"
            >
              Save &amp; Exit
            </Link>
          </div>
        </CardContent>
      </Card>
    </OnboardingShell>
  );
}
