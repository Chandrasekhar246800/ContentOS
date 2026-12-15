"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import React, { useEffect } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { OnboardingShell, StepFooterNav } from "@/components/onboarding-shell";
import { TagInput } from "@/components/tag-input";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useOnboardingProgressQuery, useOnboardingStepPersistence } from "@/hooks/use-onboarding";
import { audienceSchema } from "@/lib/onboarding-schemas";

type AudienceForm = z.infer<typeof audienceSchema>;

const AGE_GROUPS = ["13-17", "18-24", "25-34", "35-44", "45-54", "55+"] as const;

export default function AudienceStepPage(): React.ReactElement {
  const { progress } = useOnboardingProgressQuery();
  const { autosaveState, saveError, saveDraft, saveAndContinue } = useOnboardingStepPersistence();

  const saved = (progress?.step_payloads?.["audience"] ?? {}) as Partial<AudienceForm>;

  const form = useForm<AudienceForm>({
    resolver: zodResolver(audienceSchema),
    defaultValues: {
      target_age_groups: saved.target_age_groups ?? ["18-24", "25-34"],
      audience_geographies: saved.audience_geographies ?? ["India"],
      audience_languages: saved.audience_languages ?? ["English"],
      audience_interests: saved.audience_interests ?? [],
      audience_knowledge_level: saved.audience_knowledge_level ?? "intermediate",
      audience_problems: saved.audience_problems ?? [],
      desired_outcomes: saved.desired_outcomes ?? [],
    },
  });

  useEffect(() => {
    if (progress?.step_payloads?.["audience"]) {
      const s = progress.step_payloads["audience"] as Partial<AudienceForm>;
      form.reset({
        target_age_groups: s.target_age_groups ?? ["18-24", "25-34"],
        audience_geographies: s.audience_geographies ?? ["India"],
        audience_languages: s.audience_languages ?? ["English"],
        audience_interests: s.audience_interests ?? [],
        audience_knowledge_level: s.audience_knowledge_level ?? "intermediate",
        audience_problems: s.audience_problems ?? [],
        desired_outcomes: s.desired_outcomes ?? [],
      });
    }
  }, [progress, form]);

  const ageGroups = form.watch("target_age_groups");

  function toggleAgeGroup(group: string): void {
    const next = ageGroups.includes(group)
      ? ageGroups.filter((g) => g !== group)
      : [...ageGroups, group];
    form.setValue("target_age_groups", next, { shouldValidate: true });
  }

  const onSubmit = form.handleSubmit(async (values) => {
    await saveAndContinue("audience", values, "/onboarding/content-preferences");
  });

  return (
    <OnboardingShell
      currentStepNumber={4}
      title="Audience Definition"
      subtitle="Specify who watches your content, their knowledge depth, recurring frustrations, and desired outcomes."
      autosaveState={autosaveState}
      lastSavedAt={progress?.last_saved_at}
      completedSteps={progress?.completed_steps ?? []}
    >
      <Card>
        <CardHeader>
          <CardTitle>Target Audience Profile</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={(e) => void onSubmit(e)} className="space-y-5">
            <div className="grid gap-4 md:grid-cols-2">
              <div className="space-y-1.5">
                <span className="text-sm font-medium">Target Age Groups *</span>
                <div className="flex flex-wrap gap-2">
                  {AGE_GROUPS.map((group) => {
                    const checked = ageGroups.includes(group);
                    return (
                      <label
                        key={group}
                        className={`inline-flex cursor-pointer items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs ${
                          checked ? "border-primary bg-primary/10 font-medium" : "border-border"
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleAgeGroup(group)}
                        />
                        {group}
                      </label>
                    );
                  })}
                </div>
                {form.formState.errors.target_age_groups && (
                  <p role="alert" className="text-xs text-red-600">
                    {form.formState.errors.target_age_groups.message}
                  </p>
                )}
              </div>

              <div className="space-y-1">
                <label htmlFor="audience_knowledge_level" className="text-sm font-medium">
                  Audience Knowledge Level *
                </label>
                <select
                  id="audience_knowledge_level"
                  {...form.register("audience_knowledge_level")}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                >
                  <option value="beginner">Beginner (Needs clear fundamentals)</option>
                  <option value="intermediate">Intermediate (Understands basics, wants execution)</option>
                  <option value="advanced">Advanced (Wants nuanced architectural depth)</option>
                  <option value="mixed">Mixed Skill Levels</option>
                </select>
              </div>
            </div>

            <TagInput
              id="audience_geographies"
              label="Audience Geographies *"
              values={form.watch("audience_geographies")}
              onChange={(next) => form.setValue("audience_geographies", next, { shouldValidate: true })}
              suggestions={["India", "South India", "United States", "Global Diaspora"]}
              error={form.formState.errors.audience_geographies?.message}
            />

            <TagInput
              id="audience_languages"
              label="Audience Languages *"
              values={form.watch("audience_languages")}
              onChange={(next) => form.setValue("audience_languages", next, { shouldValidate: true })}
              suggestions={["English", "Telugu", "Hindi", "Tamil"]}
              error={form.formState.errors.audience_languages?.message}
            />

            <TagInput
              id="audience_interests"
              label="Audience Interests *"
              values={form.watch("audience_interests")}
              onChange={(next) => form.setValue("audience_interests", next, { shouldValidate: true })}
              placeholder="e.g., AI tools, Career growth, Practical workflows"
              suggestions={["AI Workflows", "Tech Careers", "Creator Tools", "Side Projects"]}
              error={form.formState.errors.audience_interests?.message}
            />

            <TagInput
              id="audience_problems"
              label="Key Audience Problems *"
              values={form.watch("audience_problems")}
              onChange={(next) => form.setValue("audience_problems", next, { shouldValidate: true })}
              placeholder="Add recurring pain points..."
              suggestions={["Overwhelmed by daily AI news", "Lack of practical implementation guides"]}
              error={form.formState.errors.audience_problems?.message}
            />

            <TagInput
              id="desired_outcomes"
              label="Desired Audience Outcomes *"
              values={form.watch("desired_outcomes")}
              onChange={(next) => form.setValue("desired_outcomes", next, { shouldValidate: true })}
              placeholder="Add measurable viewer transformations..."
              suggestions={["Build real projects faster", "Understand trade-offs clearly"]}
              error={form.formState.errors.desired_outcomes?.message}
            />

            {saveError && (
              <p role="alert" className="text-xs font-medium text-red-600">
                {saveError}
              </p>
            )}

            <button
              type="button"
              onClick={() => void saveDraft("audience", form.getValues())}
              className="text-xs underline text-muted-foreground hover:text-foreground"
            >
              Save draft now
            </button>

            <StepFooterNav
              backHref="/onboarding/niche"
              onNext={() => void onSubmit()}
              submitting={autosaveState === "saving"}
            />
          </form>
        </CardContent>
      </Card>
    </OnboardingShell>
  );
}
