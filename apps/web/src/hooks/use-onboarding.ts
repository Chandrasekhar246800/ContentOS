"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import {
  ApiClientError,
  getOnboardingProgress,
  type OnboardingProgressResponse,
  saveOnboardingStep,
  startOrResumeOnboarding,
} from "@/lib/api-client";
import { ONBOARDING_STEPS, type OnboardingStepKey } from "@/lib/onboarding-schemas";

export const ONBOARDING_PROGRESS_QUERY_KEY = ["onboarding-progress"] as const;

export function getResumeRoute(progress: OnboardingProgressResponse | undefined): string {
  if (!progress) return "/onboarding/welcome";
  if (progress.status === "completed") return "/onboarding/complete";
  const found = ONBOARDING_STEPS.find((s) => s.step === progress.current_step);
  return found?.href ?? "/onboarding/creator-info";
}

export function useOnboardingProgressQuery(): {
  progress: OnboardingProgressResponse | undefined;
  isLoading: boolean;
  isError: boolean;
  error: unknown;
  notStarted: boolean;
  refetch: () => Promise<unknown>;
} {
  const query = useQuery({
    queryKey: ONBOARDING_PROGRESS_QUERY_KEY,
    queryFn: async () => getOnboardingProgress(),
    retry: (count, err) => {
      if (err instanceof ApiClientError && err.status === 404) return false;
      return count < 1;
    },
  });

  const notStarted =
    query.error instanceof ApiClientError && query.error.status === 404;

  return {
    progress: query.data,
    isLoading: query.isLoading,
    isError: query.isError && !notStarted,
    error: query.error,
    notStarted,
    refetch: query.refetch,
  };
}

export function useOnboardingStepPersistence(): {
  autosaveState: "idle" | "saving" | "saved" | "error";
  saveError: string | null;
  saveDraft: (stepKey: OnboardingStepKey, payload: Record<string, unknown>) => Promise<void>;
  saveAndContinue: (
    stepKey: OnboardingStepKey,
    payload: Record<string, unknown>,
    nextHref: string
  ) => Promise<void>;
  startMutation: ReturnType<typeof useMutation<OnboardingProgressResponse, unknown, string | null>>;
} {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [autosaveState, setAutosaveState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [saveError, setSaveError] = useState<string | null>(null);

  const startMutation = useMutation({
    mutationFn: (initialName: string | null) =>
      startOrResumeOnboarding({ initial_creator_name: initialName }),
    onSuccess: (data) => {
      queryClient.setQueryData(ONBOARDING_PROGRESS_QUERY_KEY, data);
    },
  });

  async function saveDraft(
    stepKey: OnboardingStepKey,
    payload: Record<string, unknown>
  ): Promise<void> {
    setAutosaveState("saving");
    setSaveError(null);
    try {
      const updated = await saveOnboardingStep({
        step_key: stepKey,
        payload,
        mark_completed: false,
      });
      queryClient.setQueryData(ONBOARDING_PROGRESS_QUERY_KEY, updated);
      setAutosaveState("saved");
    } catch (err) {
      setAutosaveState("error");
      setSaveError(err instanceof Error ? err.message : "Failed to autosave progress.");
    }
  }

  async function saveAndContinue(
    stepKey: OnboardingStepKey,
    payload: Record<string, unknown>,
    nextHref: string
  ): Promise<void> {
    setAutosaveState("saving");
    setSaveError(null);
    try {
      const updated = await saveOnboardingStep({
        step_key: stepKey,
        payload,
        mark_completed: true,
      });
      queryClient.setQueryData(ONBOARDING_PROGRESS_QUERY_KEY, updated);
      setAutosaveState("saved");
      router.push(nextHref);
    } catch (err) {
      setAutosaveState("error");
      setSaveError(err instanceof Error ? err.message : "Failed to save onboarding step.");
    }
  }

  return {
    autosaveState,
    saveError,
    saveDraft,
    saveAndContinue,
    startMutation,
  };
}
