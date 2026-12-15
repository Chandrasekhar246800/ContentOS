"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import React, { useEffect } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { OnboardingShell, StepFooterNav } from "@/components/onboarding-shell";
import { TagInput } from "@/components/tag-input";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useOnboardingProgressQuery, useOnboardingStepPersistence } from "@/hooks/use-onboarding";
import { nicheSchema } from "@/lib/onboarding-schemas";

type NicheForm = z.infer<typeof nicheSchema>;

export default function NicheStepPage(): React.ReactElement {
  const { progress } = useOnboardingProgressQuery();
  const { autosaveState, saveError, saveDraft, saveAndContinue } = useOnboardingStepPersistence();

  const saved = (progress?.step_payloads?.["niche"] ?? {}) as Partial<NicheForm>;

  const form = useForm<NicheForm>({
    resolver: zodResolver(nicheSchema),
    defaultValues: {
      primary_niche: saved.primary_niche ?? "",
      secondary_niches: saved.secondary_niches ?? [],
      topics_of_interest: saved.topics_of_interest ?? [],
      topics_to_avoid: saved.topics_to_avoid ?? [],
      areas_of_expertise: saved.areas_of_expertise ?? [],
      preferred_categories: saved.preferred_categories ?? [],
    },
  });

  useEffect(() => {
    if (progress?.step_payloads?.["niche"]) {
      const s = progress.step_payloads["niche"] as Partial<NicheForm>;
      form.reset({
        primary_niche: s.primary_niche ?? "",
        secondary_niches: s.secondary_niches ?? [],
        topics_of_interest: s.topics_of_interest ?? [],
        topics_to_avoid: s.topics_to_avoid ?? [],
        areas_of_expertise: s.areas_of_expertise ?? [],
        preferred_categories: s.preferred_categories ?? [],
      });
    }
  }, [progress, form]);

  const onSubmit = form.handleSubmit(async (values) => {
    await saveAndContinue("niche", values, "/onboarding/audience");
  });

  return (
    <OnboardingShell
      currentStepNumber={3}
      title="Niche Selection & Restrictions"
      subtitle="Define your core niche (plus up to 5 secondary niches) and set hard exclusions preserved across all AI recommendations."
      autosaveState={autosaveState}
      lastSavedAt={progress?.last_saved_at}
      completedSteps={progress?.completed_steps ?? []}
    >
      <Card>
        <CardHeader>
          <CardTitle>Niche Positioning</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={(e) => void onSubmit(e)} className="space-y-5">
            <div className="space-y-1">
              <label htmlFor="primary_niche" className="text-sm font-medium">
                Primary Niche *
              </label>
              <input
                id="primary_niche"
                {...form.register("primary_niche")}
                className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                placeholder="e.g., AI Engineering & Productivity"
              />
              {form.formState.errors.primary_niche && (
                <p role="alert" className="text-xs text-red-600">
                  {form.formState.errors.primary_niche.message}
                </p>
              )}
            </div>

            <TagInput
              id="secondary_niches"
              label="Secondary Niches (max 5)"
              values={form.watch("secondary_niches")}
              onChange={(next) => form.setValue("secondary_niches", next, { shouldValidate: true })}
              maxItems={5}
              placeholder="Add custom or suggested niche..."
              suggestions={["Creator Economy", "SaaS Bootstrapping", "Personal Finance", "Design Systems"]}
              error={form.formState.errors.secondary_niches?.message}
            />

            <TagInput
              id="topics_of_interest"
              label="Topics of Interest *"
              values={form.watch("topics_of_interest")}
              onChange={(next) => form.setValue("topics_of_interest", next, { shouldValidate: true })}
              placeholder="e.g., Local LLMs, Developer Workflows"
              suggestions={["Local LLMs", "AI Agents", "Creator Monetization", "Tech Breakdowns"]}
              error={form.formState.errors.topics_of_interest?.message}
            />

            <TagInput
              id="topics_to_avoid"
              label="Topics to Avoid (Hard AI Exclusions)"
              values={form.watch("topics_to_avoid")}
              onChange={(next) => form.setValue("topics_to_avoid", next, { shouldValidate: true })}
              placeholder="e.g., Crypto gambling, Partisan politics"
              helperText="Excluded topics are stored as hard restrictions for future trend filtering and AI prompts."
              suggestions={["Crypto Hype", "Clickbait Drama", "Unverified Medical Claims"]}
            />

            <TagInput
              id="areas_of_expertise"
              label="Areas of Expertise *"
              values={form.watch("areas_of_expertise")}
              onChange={(next) => form.setValue("areas_of_expertise", next, { shouldValidate: true })}
              placeholder="e.g., Software Architecture, Product Strategy"
              suggestions={["Full-Stack Systems", "Storytelling", "Video Production", "Growth Analytics"]}
              error={form.formState.errors.areas_of_expertise?.message}
            />

            <TagInput
              id="preferred_categories"
              label="Preferred Content Categories"
              values={form.watch("preferred_categories")}
              onChange={(next) => form.setValue("preferred_categories", next, { shouldValidate: true })}
              placeholder="e.g., Deep Dives, Tool Comparisons"
              suggestions={["Deep Dives", "Case Studies", "Tutorials", "Tool Reviews"]}
            />

            {saveError && (
              <p role="alert" className="text-xs font-medium text-red-600">
                {saveError}
              </p>
            )}

            <button
              type="button"
              onClick={() => void saveDraft("niche", form.getValues())}
              className="text-xs underline text-muted-foreground hover:text-foreground"
            >
              Save draft now
            </button>

            <StepFooterNav
              backHref="/onboarding/creator-info"
              onNext={() => void onSubmit()}
              submitting={autosaveState === "saving"}
            />
          </form>
        </CardContent>
      </Card>
    </OnboardingShell>
  );
}
