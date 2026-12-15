"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import React, { useEffect } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { OnboardingShell, StepFooterNav } from "@/components/onboarding-shell";
import { TagInput } from "@/components/tag-input";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useOnboardingProgressQuery, useOnboardingStepPersistence } from "@/hooks/use-onboarding";
import { CONTENT_STYLES, contentPreferencesSchema } from "@/lib/onboarding-schemas";

type ContentPrefsForm = z.infer<typeof contentPreferencesSchema>;

const DEFAULT_STYLES: ContentPrefsForm["content_styles"] = [
  { style: "educational", priority: 5 },
  { style: "tutorials", priority: 4 },
  { style: "storytelling", priority: 4 },
];

export default function ContentPreferencesStepPage(): React.ReactElement {
  const { progress } = useOnboardingProgressQuery();
  const { autosaveState, saveError, saveDraft, saveAndContinue } = useOnboardingStepPersistence();

  const saved = (progress?.step_payloads?.["content-preferences"] ?? {}) as Partial<ContentPrefsForm>;

  const form = useForm<ContentPrefsForm>({
    resolver: zodResolver(contentPreferencesSchema),
    defaultValues: {
      content_styles: saved.content_styles ?? DEFAULT_STYLES,
      personality: {
        communication_style: saved.personality?.communication_style ?? "Clear and direct mentor",
        humor_preference: saved.personality?.humor_preference ?? "subtle",
        storytelling_style:
          saved.personality?.storytelling_style ?? "Problem -> Architecture -> Result",
        technical_depth: saved.personality?.technical_depth ?? "balanced",
        preferred_hooks: saved.personality?.preferred_hooks ?? ["Contrarian insight"],
        emotional_tone: saved.personality?.emotional_tone ?? "Encouraging and analytical",
        presentation_preferences: saved.personality?.presentation_preferences ?? [
          "Talking head + screen demos",
        ],
        content_values: saved.personality?.content_values ?? ["Evidence-based accuracy"],
      },
      production_constraints: {
        videos_per_week: saved.production_constraints?.videos_per_week ?? 2,
        avg_video_length_minutes: saved.production_constraints?.avg_video_length_minutes ?? 12,
        editing_capacity: saved.production_constraints?.editing_capacity ?? "part_time",
        research_capacity: saved.production_constraints?.research_capacity ?? "part_time",
        available_equipment: saved.production_constraints?.available_equipment ?? [
          "Mirrorless camera",
          "USB/XLR mic",
        ],
        team_size: saved.production_constraints?.team_size ?? 1,
        production_budget_tier: saved.production_constraints?.production_budget_tier ?? "lean",
      },
    },
  });

  useEffect(() => {
    if (progress?.step_payloads?.["content-preferences"]) {
      const s = progress.step_payloads["content-preferences"] as Partial<ContentPrefsForm>;
      form.reset({
        content_styles: s.content_styles ?? DEFAULT_STYLES,
        personality: s.personality ?? form.getValues("personality"),
        production_constraints: s.production_constraints ?? form.getValues("production_constraints"),
      });
    }
  }, [progress, form]);

  const selectedStyles = form.watch("content_styles");

  function setStylePriority(
    styleKey: ContentPrefsForm["content_styles"][number]["style"],
    enabled: boolean,
    priority: number
  ): void {
    const remaining = selectedStyles.filter((s) => s.style !== styleKey);
    const next = enabled ? [...remaining, { style: styleKey, priority }] : remaining;
    form.setValue("content_styles", next, { shouldValidate: true });
  }

  const onSubmit = form.handleSubmit(async (values) => {
    await saveAndContinue("content-preferences", values, "/onboarding/platforms");
  });

  return (
    <OnboardingShell
      currentStepNumber={5}
      title="Content Preferences, Personality & Capacity"
      subtitle="Rank your content formats (1–5), capture creator voice nuances, and anchor recommendations to real weekly capacity."
      autosaveState={autosaveState}
      lastSavedAt={progress?.last_saved_at}
      completedSteps={progress?.completed_steps ?? []}
    >
      <form onSubmit={(e) => void onSubmit(e)} className="space-y-6">
        <Card>
          <CardHeader>
            <CardTitle>A. Content Styles &amp; Relative Priority (1–5)</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid gap-3 md:grid-cols-3">
              {CONTENT_STYLES.map((item) => {
                const match = selectedStyles.find((s) => s.style === item.key);
                const enabled = Boolean(match);
                const priority = match?.priority ?? 3;
                return (
                  <div
                    key={item.key}
                    className={`rounded-lg border p-3 ${
                      enabled ? "border-primary bg-primary/5" : "border-border"
                    }`}
                  >
                    <label className="flex cursor-pointer items-center justify-between text-sm font-medium">
                      <span>{item.label}</span>
                      <input
                        type="checkbox"
                        checked={enabled}
                        onChange={(e) => setStylePriority(item.key, e.target.checked, priority)}
                      />
                    </label>
                    {enabled && (
                      <div className="mt-2 flex items-center justify-between gap-2 text-xs">
                        <span className="text-muted-foreground">Priority:</span>
                        <select
                          aria-label={`${item.label} priority`}
                          value={priority}
                          onChange={(e) => setStylePriority(item.key, true, Number(e.target.value))}
                          className="h-7 rounded border border-input bg-background px-2"
                        >
                          {[1, 2, 3, 4, 5].map((n) => (
                            <option key={n} value={n}>
                              {n} {n === 5 ? "(Highest)" : n === 1 ? "(Low)" : ""}
                            </option>
                          ))}
                        </select>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
            {form.formState.errors.content_styles && (
              <p role="alert" className="text-xs text-red-600">
                {form.formState.errors.content_styles.message}
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>B. Creator Personality &amp; Voice</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-4 md:grid-cols-2">
              <div className="space-y-1">
                <label htmlFor="communication_style" className="text-sm font-medium">
                  Communication Style *
                </label>
                <input
                  id="communication_style"
                  {...form.register("personality.communication_style")}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                />
              </div>

              <div className="space-y-1">
                <label htmlFor="humor_preference" className="text-sm font-medium">
                  Humor Preference
                </label>
                <select
                  id="humor_preference"
                  {...form.register("personality.humor_preference")}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                >
                  <option value="none">None / Strictly Serious</option>
                  <option value="subtle">Subtle &amp; Conversational</option>
                  <option value="dry_wit">Dry Wit</option>
                  <option value="high_energy">High Energy</option>
                  <option value="satirical">Satirical</option>
                </select>
              </div>

              <div className="space-y-1">
                <label htmlFor="storytelling_style" className="text-sm font-medium">
                  Storytelling Structure *
                </label>
                <input
                  id="storytelling_style"
                  {...form.register("personality.storytelling_style")}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                />
              </div>

              <div className="space-y-1">
                <label htmlFor="technical_depth" className="text-sm font-medium">
                  Technical Depth
                </label>
                <select
                  id="technical_depth"
                  {...form.register("personality.technical_depth")}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                >
                  <option value="accessible">Accessible (Jargon-free)</option>
                  <option value="balanced">Balanced (Practical depth)</option>
                  <option value="deep_dive">Deep Dive (Expert rigor)</option>
                </select>
              </div>

              <div className="space-y-1 md:col-span-2">
                <label htmlFor="emotional_tone" className="text-sm font-medium">
                  Emotional Tone *
                </label>
                <input
                  id="emotional_tone"
                  {...form.register("personality.emotional_tone")}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                />
              </div>
            </div>

            <TagInput
              id="preferred_hooks"
              label="Preferred Hooks *"
              values={form.watch("personality.preferred_hooks")}
              onChange={(next) =>
                form.setValue("personality.preferred_hooks", next, { shouldValidate: true })
              }
              suggestions={["Contrarian insight", "Live benchmark", "Real cost breakdown"]}
              error={form.formState.errors.personality?.preferred_hooks?.message}
            />

            <TagInput
              id="presentation_preferences"
              label="Presentation Preferences *"
              values={form.watch("personality.presentation_preferences")}
              onChange={(next) =>
                form.setValue("personality.presentation_preferences", next, {
                  shouldValidate: true,
                })
              }
              suggestions={["Talking head + screen demos", "Whiteboard diagrams", "B-roll voiceover"]}
              error={form.formState.errors.personality?.presentation_preferences?.message}
            />

            <TagInput
              id="content_values"
              label="Core Content Values *"
              values={form.watch("personality.content_values")}
              onChange={(next) =>
                form.setValue("personality.content_values", next, { shouldValidate: true })
              }
              suggestions={["Evidence-based accuracy", "Zero hype", "Reproducible steps"]}
              error={form.formState.errors.personality?.content_values?.message}
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>C. Production Constraints</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-4 md:grid-cols-3">
              <div className="space-y-1">
                <label htmlFor="videos_per_week" className="text-sm font-medium">
                  Videos per Week
                </label>
                <input
                  id="videos_per_week"
                  type="number"
                  min={1}
                  max={35}
                  {...form.register("production_constraints.videos_per_week", {
                    valueAsNumber: true,
                  })}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                />
              </div>

              <div className="space-y-1">
                <label htmlFor="avg_video_length_minutes" className="text-sm font-medium">
                  Avg Length (minutes)
                </label>
                <input
                  id="avg_video_length_minutes"
                  type="number"
                  min={1}
                  max={180}
                  {...form.register("production_constraints.avg_video_length_minutes", {
                    valueAsNumber: true,
                  })}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                />
              </div>

              <div className="space-y-1">
                <label htmlFor="team_size" className="text-sm font-medium">
                  Team Size
                </label>
                <input
                  id="team_size"
                  type="number"
                  min={1}
                  max={100}
                  {...form.register("production_constraints.team_size", { valueAsNumber: true })}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                />
              </div>

              <div className="space-y-1">
                <label htmlFor="editing_capacity" className="text-sm font-medium">
                  Editing Capacity
                </label>
                <select
                  id="editing_capacity"
                  {...form.register("production_constraints.editing_capacity")}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                >
                  <option value="solo_minimal">Solo Minimal</option>
                  <option value="part_time">Part-Time Editor / Creator</option>
                  <option value="dedicated">Dedicated Editor</option>
                  <option value="studio_team">Studio Production Team</option>
                </select>
              </div>

              <div className="space-y-1">
                <label htmlFor="research_capacity" className="text-sm font-medium">
                  Research Capacity
                </label>
                <select
                  id="research_capacity"
                  {...form.register("production_constraints.research_capacity")}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                >
                  <option value="solo_minimal">Solo Minimal</option>
                  <option value="part_time">Part-Time Researcher</option>
                  <option value="dedicated">Dedicated Researcher</option>
                  <option value="studio_team">Studio Research Team</option>
                </select>
              </div>

              <div className="space-y-1">
                <label htmlFor="production_budget_tier" className="text-sm font-medium">
                  Budget Tier
                </label>
                <select
                  id="production_budget_tier"
                  {...form.register("production_constraints.production_budget_tier")}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                >
                  <option value="zero_budget">Zero Extra Budget</option>
                  <option value="lean">Lean</option>
                  <option value="growth">Growth</option>
                  <option value="production_studio">Production Studio</option>
                </select>
              </div>
            </div>

            <TagInput
              id="available_equipment"
              label="Available Equipment"
              values={form.watch("production_constraints.available_equipment")}
              onChange={(next) =>
                form.setValue("production_constraints.available_equipment", next, {
                  shouldValidate: true,
                })
              }
              suggestions={["Mirrorless camera", "USB/XLR mic", "Softbox light", "Screen capture"]}
            />

            {saveError && (
              <p role="alert" className="text-xs font-medium text-red-600">
                {saveError}
              </p>
            )}

            <button
              type="button"
              onClick={() => void saveDraft("content-preferences", form.getValues())}
              className="text-xs underline text-muted-foreground hover:text-foreground"
            >
              Save draft now
            </button>

            <StepFooterNav
              backHref="/onboarding/audience"
              onNext={() => void onSubmit()}
              submitting={autosaveState === "saving"}
            />
          </CardContent>
        </Card>
      </form>
    </OnboardingShell>
  );
}
