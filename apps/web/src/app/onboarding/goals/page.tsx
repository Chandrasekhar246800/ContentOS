"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import React, { useEffect } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { OnboardingShell, StepFooterNav } from "@/components/onboarding-shell";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useOnboardingProgressQuery, useOnboardingStepPersistence } from "@/hooks/use-onboarding";
import { GOAL_OPTIONS, goalsSchema } from "@/lib/onboarding-schemas";

type GoalsForm = z.infer<typeof goalsSchema>;

export default function GoalsStepPage(): React.ReactElement {
  const { progress } = useOnboardingProgressQuery();
  const { autosaveState, saveError, saveAndContinue } = useOnboardingStepPersistence();

  const saved = (progress?.step_payloads?.["goals"] ?? {}) as Partial<GoalsForm>;

  const form = useForm<GoalsForm>({
    resolver: zodResolver(goalsSchema),
    defaultValues: {
      primary_goal: saved.primary_goal ?? "authority_building",
      secondary_goals: saved.secondary_goals ?? [
        { goal: "follower_growth", rank: 1 },
        { goal: "brand_partnerships", rank: 2 },
      ],
      target_horizon_months: saved.target_horizon_months ?? 6,
      custom_goal_notes: saved.custom_goal_notes ?? "",
    },
  });

  useEffect(() => {
    if (progress?.step_payloads?.["goals"]) {
      const s = progress.step_payloads["goals"] as Partial<GoalsForm>;
      form.reset({
        primary_goal: s.primary_goal ?? "authority_building",
        secondary_goals: s.secondary_goals ?? [],
        target_horizon_months: s.target_horizon_months ?? 6,
        custom_goal_notes: s.custom_goal_notes ?? "",
      });
    }
  }, [progress, form]);

  const secondaryGoals = form.watch("secondary_goals");

  function toggleSecondaryGoal(
    goalKey: GoalsForm["secondary_goals"][number]["goal"],
    enabled: boolean,
    rank: number
  ): void {
    const rest = secondaryGoals.filter((g) => g.goal !== goalKey);
    const next = enabled ? [...rest, { goal: goalKey, rank }] : rest;
    form.setValue("secondary_goals", next, { shouldValidate: true });
  }

  const onSubmit = form.handleSubmit(async (values) => {
    await saveAndContinue("goals", values, "/onboarding/persona-review");
  });

  return (
    <OnboardingShell
      currentStepNumber={7}
      title="Creator Growth Goals"
      subtitle="Select your primary objective and rank secondary goals so scoring prioritizes outcomes that matter to you."
      autosaveState={autosaveState}
      lastSavedAt={progress?.last_saved_at}
      completedSteps={progress?.completed_steps ?? []}
    >
      <Card>
        <CardHeader>
          <CardTitle>Objectives &amp; Horizon</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={(e) => void onSubmit(e)} className="space-y-5">
            <div className="grid gap-4 md:grid-cols-2">
              <div className="space-y-1">
                <label htmlFor="primary_goal" className="text-sm font-medium">
                  Primary Goal *
                </label>
                <select
                  id="primary_goal"
                  {...form.register("primary_goal")}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                >
                  {GOAL_OPTIONS.map((g) => (
                    <option key={g.key} value={g.key}>
                      {g.label}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1">
                <label htmlFor="target_horizon_months" className="text-sm font-medium">
                  Target Horizon (Months)
                </label>
                <input
                  id="target_horizon_months"
                  type="number"
                  min={1}
                  max={60}
                  {...form.register("target_horizon_months", { valueAsNumber: true })}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                />
              </div>
            </div>

            <div className="space-y-2">
              <span className="text-sm font-medium">Secondary Goals (ranked 1–7)</span>
              <div className="grid gap-2.5 md:grid-cols-2">
                {GOAL_OPTIONS.map((item) => {
                  const found = secondaryGoals.find((g) => g.goal === item.key);
                  const checked = Boolean(found);
                  const rank = found?.rank ?? 1;
                  return (
                    <div
                      key={item.key}
                      className={`flex items-center justify-between rounded-md border px-3 py-2 text-sm ${
                        checked ? "border-primary bg-primary/5" : "border-border"
                      }`}
                    >
                      <label className="flex cursor-pointer items-center gap-2">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={(e) => toggleSecondaryGoal(item.key, e.target.checked, rank)}
                        />
                        <span>{item.label}</span>
                      </label>
                      {checked && (
                        <select
                          aria-label={`${item.label} rank`}
                          value={rank}
                          onChange={(e) =>
                            toggleSecondaryGoal(item.key, true, Number(e.target.value))
                          }
                          className="h-7 rounded border border-input bg-background px-2 text-xs"
                        >
                          {[1, 2, 3, 4, 5, 6, 7].map((r) => (
                            <option key={r} value={r}>
                              Rank #{r}
                            </option>
                          ))}
                        </select>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="space-y-1">
              <label htmlFor="custom_goal_notes" className="text-sm font-medium">
                Custom Notes (optional)
              </label>
              <textarea
                id="custom_goal_notes"
                rows={3}
                {...form.register("custom_goal_notes")}
                className="w-full rounded-md border border-input bg-background p-3 text-sm"
                placeholder="Any specific milestone, product launch window, or partnership criteria..."
              />
            </div>

            {saveError && (
              <p role="alert" className="text-xs font-medium text-red-600">
                {saveError}
              </p>
            )}

            <StepFooterNav
              backHref="/onboarding/platforms"
              onNext={() => void onSubmit()}
              nextLabel="Save & Review Persona"
              submitting={autosaveState === "saving"}
            />
          </form>
        </CardContent>
      </Card>
    </OnboardingShell>
  );
}
