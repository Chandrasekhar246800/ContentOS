"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Sparkles } from "lucide-react";
import Link from "next/link";
import React from "react";
import { OnboardingShell } from "@/components/onboarding-shell";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  type CompleteOnboardingResponse,
  getActivePersona,
  getMyCreatorProfile,
} from "@/lib/api-client";

export default function OnboardingCompletePage(): React.ReactElement {
  const queryClient = useQueryClient();
  const completionCache = queryClient.getQueryData<CompleteOnboardingResponse>([
    "last-onboarding-completion",
  ]);

  const profileQuery = useQuery({
    queryKey: ["creator-profile-me"],
    queryFn: getMyCreatorProfile,
  });

  const personaQuery = useQuery({
    queryKey: ["active-persona"],
    queryFn: getActivePersona,
  });

  const profile = completionCache?.creator_profile ?? profileQuery.data;
  const persona = completionCache?.persona ?? personaQuery.data;
  const activeVersion = persona?.active_version;

  return (
    <OnboardingShell
      currentStepNumber={9}
      title="Creator Persona Activated"
      subtitle="Your structured Creator Persona is now live, versioned, and protected in PostgreSQL."
      completedSteps={[1, 2, 3, 4, 5, 6, 7, 8, 9]}
    >
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle className="flex items-center gap-2">
              <CheckCircle2 className="h-5 w-5 text-emerald-600" />
              Onboarding Complete
            </CardTitle>
            {activeVersion && (
              <Badge variant="default">
                Active Persona v{activeVersion.version_number} ({activeVersion.source_reason})
              </Badge>
            )}
          </div>
        </CardHeader>
        <CardContent className="space-y-4 text-sm">
          {profile && (
            <div className="grid gap-3 rounded-lg border border-border bg-muted/20 p-4 md:grid-cols-3">
              <div>
                <div className="text-xs text-muted-foreground">Creator</div>
                <div className="font-medium">{profile.display_name}</div>
              </div>
              <div>
                <div className="text-xs text-muted-foreground">Primary Language</div>
                <div className="font-medium">{profile.primary_language}</div>
              </div>
              <div>
                <div className="text-xs text-muted-foreground">Primary Platform</div>
                <div className="font-medium uppercase">{profile.primary_platform}</div>
              </div>
            </div>
          )}

          {activeVersion && (
            <div className="space-y-3">
              <div className="grid gap-3 md:grid-cols-2">
                <div className="rounded-lg border border-border p-3">
                  <div className="text-xs text-muted-foreground">Persona Generation Status</div>
                  <div className="mt-1 font-medium">
                    Active — Version v{activeVersion.version_number}
                  </div>
                </div>
                <div className="rounded-lg border border-border p-3">
                  <div className="text-xs text-muted-foreground">Local Embedding Status</div>
                  <div className="mt-1 flex items-center gap-2 font-medium">
                    <Badge variant="default">{activeVersion.embedding_status}</Badge>
                    <span className="text-xs text-muted-foreground">
                      {activeVersion.embedding_model ?? "ollama"}
                    </span>
                  </div>
                </div>
              </div>

              {completionCache?.ai_gateway_note && (
                <div className="flex items-center gap-2 rounded-md border border-border bg-muted/40 p-3 text-xs text-muted-foreground">
                  <Sparkles className="h-4 w-4 shrink-0" />
                  <span>{completionCache.ai_gateway_note}</span>
                </div>
              )}

              <p className="rounded-md border border-border p-3 text-xs leading-relaxed">
                {activeVersion.summary_text}
              </p>
            </div>
          )}

          <div className="flex flex-wrap gap-3 pt-2">
            <Link
              href="/app"
              className="inline-flex h-9 items-center rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground"
            >
              Go to Dashboard
            </Link>
            <Link
              href="/app/persona"
              className="inline-flex h-9 items-center rounded-md border border-border px-4 text-sm font-medium hover:bg-muted"
            >
              Manage Persona &amp; Locks
            </Link>
          </div>
        </CardContent>
      </Card>
    </OnboardingShell>
  );
}
