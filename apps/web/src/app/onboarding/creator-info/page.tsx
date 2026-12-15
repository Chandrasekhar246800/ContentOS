"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import React, { useEffect } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { OnboardingShell, StepFooterNav } from "@/components/onboarding-shell";
import { TagInput } from "@/components/tag-input";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useOnboardingProgressQuery, useOnboardingStepPersistence } from "@/hooks/use-onboarding";
import { useAuth } from "@/lib/auth-context";
import { creatorInfoSchema, PLATFORMS } from "@/lib/onboarding-schemas";

type CreatorInfoForm = z.infer<typeof creatorInfoSchema>;

export default function CreatorInfoStepPage(): React.ReactElement {
  const { user } = useAuth();
  const { progress } = useOnboardingProgressQuery();
  const { autosaveState, saveError, saveDraft, saveAndContinue } = useOnboardingStepPersistence();

  const saved = (progress?.step_payloads?.["creator-info"] ?? {}) as Partial<CreatorInfoForm>;

  const form = useForm<CreatorInfoForm>({
    resolver: zodResolver(creatorInfoSchema),
    defaultValues: {
      creator_name: saved.creator_name ?? user?.full_name ?? "",
      brand_name: saved.brand_name ?? "",
      primary_language: saved.primary_language ?? "English",
      secondary_languages: saved.secondary_languages ?? [],
      country_code: saved.country_code ?? "IN",
      target_geographies: saved.target_geographies ?? ["India"],
      primary_content_platform: saved.primary_content_platform ?? "youtube",
      active_platforms: saved.active_platforms ?? ["youtube"],
      instagram_username: saved.instagram_username ?? "",
      youtube_channel_handle: saved.youtube_channel_handle ?? "",
    },
  });

  useEffect(() => {
    if (progress?.step_payloads?.["creator-info"]) {
      const s = progress.step_payloads["creator-info"] as Partial<CreatorInfoForm>;
      form.reset({
        creator_name: s.creator_name ?? user?.full_name ?? "",
        brand_name: s.brand_name ?? "",
        primary_language: s.primary_language ?? "English",
        secondary_languages: s.secondary_languages ?? [],
        country_code: s.country_code ?? "IN",
        target_geographies: s.target_geographies ?? ["India"],
        primary_content_platform: s.primary_content_platform ?? "youtube",
        active_platforms: s.active_platforms ?? ["youtube"],
        instagram_username: s.instagram_username ?? "",
        youtube_channel_handle: s.youtube_channel_handle ?? "",
      });
    }
  }, [progress, user?.full_name, form]);

  const activePlatforms = form.watch("active_platforms");
  const secondaryLanguages = form.watch("secondary_languages");
  const targetGeographies = form.watch("target_geographies");

  function togglePlatform(platform: (typeof PLATFORMS)[number]): void {
    const exists = activePlatforms.includes(platform);
    const next = exists
      ? activePlatforms.filter((p) => p !== platform)
      : [...activePlatforms, platform];
    form.setValue("active_platforms", next, { shouldValidate: true });
  }

  const onSubmit = form.handleSubmit(async (values) => {
    await saveAndContinue("creator-info", values, "/onboarding/niche");
  });

  return (
    <OnboardingShell
      currentStepNumber={2}
      title="Creator Information"
      subtitle="Establish creator identity, primary languages, target regions, and platform presence."
      autosaveState={autosaveState}
      lastSavedAt={progress?.last_saved_at}
      completedSteps={progress?.completed_steps ?? []}
    >
      <Card>
        <CardHeader>
          <CardTitle>Identity &amp; Platforms</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={(e) => void onSubmit(e)} className="space-y-5">
            <div className="grid gap-4 md:grid-cols-2">
              <div className="space-y-1">
                <label htmlFor="creator_name" className="text-sm font-medium">
                  Creator Name *
                </label>
                <input
                  id="creator_name"
                  {...form.register("creator_name")}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                  placeholder="e.g., Aarav Sharma"
                />
                {form.formState.errors.creator_name && (
                  <p role="alert" className="text-xs text-red-600">
                    {form.formState.errors.creator_name.message}
                  </p>
                )}
              </div>

              <div className="space-y-1">
                <label htmlFor="brand_name" className="text-sm font-medium">
                  Brand / Channel Name
                </label>
                <input
                  id="brand_name"
                  {...form.register("brand_name")}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                  placeholder="Optional channel or studio brand"
                />
              </div>

              <div className="space-y-1">
                <label htmlFor="primary_language" className="text-sm font-medium">
                  Primary Content Language *
                </label>
                <input
                  id="primary_language"
                  {...form.register("primary_language")}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                  placeholder="e.g., Telugu, Hindi, English"
                />
                {form.formState.errors.primary_language && (
                  <p role="alert" className="text-xs text-red-600">
                    {form.formState.errors.primary_language.message}
                  </p>
                )}
              </div>

              <div className="space-y-1">
                <label htmlFor="country_code" className="text-sm font-medium">
                  Base Country Code *
                </label>
                <input
                  id="country_code"
                  {...form.register("country_code")}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm uppercase"
                  placeholder="IN"
                />
                {form.formState.errors.country_code && (
                  <p role="alert" className="text-xs text-red-600">
                    {form.formState.errors.country_code.message}
                  </p>
                )}
              </div>
            </div>

            <TagInput
              id="secondary_languages"
              label="Secondary Languages"
              values={secondaryLanguages}
              onChange={(next) => form.setValue("secondary_languages", next, { shouldValidate: true })}
              placeholder="e.g., Hindi, English"
              suggestions={["English", "Hindi", "Telugu", "Tamil", "Kannada"]}
              maxItems={10}
            />

            <TagInput
              id="target_geographies"
              label="Target Geographies *"
              values={targetGeographies}
              onChange={(next) => form.setValue("target_geographies", next, { shouldValidate: true })}
              placeholder="e.g., India, United States, UAE"
              suggestions={["India", "South India", "United States", "United Kingdom", "UAE"]}
              error={form.formState.errors.target_geographies?.message}
            />

            <div className="grid gap-4 md:grid-cols-2">
              <div className="space-y-1">
                <label htmlFor="primary_content_platform" className="text-sm font-medium">
                  Primary Content Platform *
                </label>
                <select
                  id="primary_content_platform"
                  {...form.register("primary_content_platform")}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                >
                  {PLATFORMS.map((p) => (
                    <option key={p} value={p}>
                      {p.toUpperCase()}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1.5">
                <span className="text-sm font-medium">Active Social Platforms *</span>
                <div className="flex flex-wrap gap-2">
                  {PLATFORMS.map((p) => {
                    const checked = activePlatforms.includes(p);
                    return (
                      <label
                        key={p}
                        className={`inline-flex cursor-pointer items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs ${
                          checked ? "border-primary bg-primary/10 font-medium" : "border-border"
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => togglePlatform(p)}
                        />
                        {p}
                      </label>
                    );
                  })}
                </div>
                {form.formState.errors.active_platforms && (
                  <p role="alert" className="text-xs text-red-600">
                    {form.formState.errors.active_platforms.message}
                  </p>
                )}
              </div>

              <div className="space-y-1">
                <label htmlFor="instagram_username" className="text-sm font-medium">
                  Instagram Username (optional)
                </label>
                <input
                  id="instagram_username"
                  {...form.register("instagram_username")}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                  placeholder="@creatorhandle"
                />
              </div>

              <div className="space-y-1">
                <label htmlFor="youtube_channel_handle" className="text-sm font-medium">
                  YouTube Handle (optional)
                </label>
                <input
                  id="youtube_channel_handle"
                  {...form.register("youtube_channel_handle")}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                  placeholder="@channelname"
                />
              </div>
            </div>

            {saveError && (
              <p role="alert" className="text-xs font-medium text-red-600">
                {saveError}
              </p>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2">
              <button
                type="button"
                onClick={() => void saveDraft("creator-info", form.getValues())}
                className="text-xs underline text-muted-foreground hover:text-foreground"
              >
                Save draft now
              </button>
            </div>

            <StepFooterNav
              backHref="/onboarding/welcome"
              onNext={() => void onSubmit()}
              submitting={autosaveState === "saving"}
            />
          </form>
        </CardContent>
      </Card>
    </OnboardingShell>
  );
}
