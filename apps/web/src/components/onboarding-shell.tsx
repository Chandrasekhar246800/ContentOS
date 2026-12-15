"use client";

import { CheckCircle2, Clock, Loader2, LogOut, Sparkles } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import React, { useEffect } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth-context";
import { ONBOARDING_STEPS } from "@/lib/onboarding-schemas";

interface OnboardingShellProps {
  currentStepNumber: number;
  title: string;
  subtitle: string;
  autosaveState?: "idle" | "saving" | "saved" | "error";
  lastSavedAt?: string | null;
  completedSteps?: number[];
  children: React.ReactNode;
}

export function OnboardingShell({
  currentStepNumber,
  title,
  subtitle,
  autosaveState = "idle",
  lastSavedAt = null,
  completedSteps = [],
  children,
}: OnboardingShellProps): React.ReactElement {
  const router = useRouter();
  const { loading, authenticated } = useAuth();

  useEffect(() => {
    if (!loading && !authenticated) {
      router.replace("/login");
    }
  }, [loading, authenticated, router]);

  if (loading || !authenticated) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <p className="text-sm text-muted-foreground">Loading creator onboarding workspace...</p>
      </div>
    );
  }

  const progressPct = Math.round((currentStepNumber / ONBOARDING_STEPS.length) * 100);

  return (
    <div className="min-h-screen bg-muted/20">
      <a
        href="#onboarding-main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-primary-foreground"
      >
        Skip to onboarding step
      </a>

      <header className="border-b border-border bg-card">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-3">
            <Link href="/app" className="font-bold tracking-tight">
              ContentOS
            </Link>
            <Badge variant="default" className="gap-1">
              <Sparkles className="h-3 w-3" />
              Persona Onboarding
            </Badge>
            <span className="text-xs text-muted-foreground">
              Step {currentStepNumber} of {ONBOARDING_STEPS.length} ({progressPct}%)
            </span>
          </div>

          <div className="flex items-center gap-3">
            <div aria-live="polite" className="flex items-center gap-1.5 text-xs text-muted-foreground">
              {autosaveState === "saving" && (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  <span>Autosaving...</span>
                </>
              )}
              {autosaveState === "saved" && (
                <>
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                  <span>
                    Saved
                    {lastSavedAt
                      ? ` at ${new Date(lastSavedAt).toLocaleTimeString([], {
                          hour: "2-digit",
                          minute: "2-digit",
                        })}`
                      : ""}
                  </span>
                </>
              )}
              {autosaveState === "error" && (
                <span className="font-medium text-red-600">Save failed — retry before advancing</span>
              )}
              {autosaveState === "idle" && (
                <>
                  <Clock className="h-3.5 w-3.5" />
                  <span>Server-persisted</span>
                </>
              )}
            </div>

            <Link
              href="/app"
              className="inline-flex h-8 items-center rounded-md border border-border px-3 text-xs font-medium hover:bg-muted"
            >
              <LogOut className="mr-1.5 h-3.5 w-3.5" />
              Save &amp; Exit
            </Link>
          </div>
        </div>

        <div className="h-1.5 w-full bg-muted">
          <div
            className="h-full bg-primary transition-all duration-300"
            style={{ width: `${progressPct}%` }}
            role="progressbar"
            aria-valuenow={progressPct}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label="Onboarding progress"
          />
        </div>
      </header>

      <div className="mx-auto grid max-w-6xl gap-6 px-6 py-8 lg:grid-cols-[260px_1fr]">
        <aside aria-label="Onboarding steps" className="space-y-1.5">
          {ONBOARDING_STEPS.map((item) => {
            const isCurrent = item.step === currentStepNumber;
            const isDone = completedSteps.includes(item.step);
            const canNavigate = isDone || item.step <= currentStepNumber;

            return (
              <div key={item.key}>
                {canNavigate ? (
                  <Link
                    href={item.href}
                    aria-current={isCurrent ? "step" : undefined}
                    className={`flex items-start gap-3 rounded-lg border px-3 py-2.5 text-sm transition-colors ${
                      isCurrent
                        ? "border-primary bg-primary text-primary-foreground"
                        : "border-transparent bg-card hover:border-border hover:bg-muted/60"
                    }`}
                  >
                    <span
                      className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-xs font-semibold ${
                        isCurrent
                          ? "bg-primary-foreground text-primary"
                          : isDone
                          ? "bg-emerald-600 text-white"
                          : "bg-muted text-muted-foreground"
                      }`}
                    >
                      {isDone && !isCurrent ? "✓" : item.step}
                    </span>
                    <div className="min-w-0">
                      <div className="font-medium leading-tight">{item.label}</div>
                      <div
                        className={`text-xs ${
                          isCurrent ? "text-primary-foreground/80" : "text-muted-foreground"
                        }`}
                      >
                        {item.description}
                      </div>
                    </div>
                  </Link>
                ) : (
                  <div className="flex items-start gap-3 rounded-lg px-3 py-2.5 text-sm opacity-50">
                    <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-semibold text-muted-foreground">
                      {item.step}
                    </span>
                    <div>
                      <div className="font-medium leading-tight">{item.label}</div>
                      <div className="text-xs text-muted-foreground">{item.description}</div>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </aside>

        <main id="onboarding-main" className="space-y-6">
          <div className="space-y-1">
            <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
            <p className="text-sm text-muted-foreground">{subtitle}</p>
          </div>
          {children}
        </main>
      </div>
    </div>
  );
}

export function StepFooterNav({
  backHref,
  onNext,
  nextLabel = "Save & Continue",
  submitting = false,
  disableNext = false,
}: {
  backHref?: string;
  onNext?: () => void;
  nextLabel?: string;
  submitting?: boolean;
  disableNext?: boolean;
}): React.ReactElement {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
      {backHref ? (
        <Link
          href={backHref}
          className="inline-flex h-9 items-center rounded-md border border-border bg-background px-4 text-sm font-medium hover:bg-muted"
        >
          Back
        </Link>
      ) : (
        <span />
      )}
      {onNext && (
        <Button type="button" onClick={onNext} disabled={submitting || disableNext}>
          {submitting ? "Saving..." : nextLabel}
        </Button>
      )}
    </div>
  );
}
