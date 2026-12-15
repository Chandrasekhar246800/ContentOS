"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import React, { useEffect, useState } from "react";
import { AppShell } from "@/components/app-shell";
import { TagInput } from "@/components/tag-input";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { editActivePersona, getActivePersona } from "@/lib/api-client";

export default function EditPersonaPage(): React.ReactElement {
  const router = useRouter();
  const queryClient = useQueryClient();

  const personaQuery = useQuery({
    queryKey: ["active-persona"],
    queryFn: getActivePersona,
    retry: 0,
  });

  const activeVersion = personaQuery.data?.active_version;

  const [summaryText, setSummaryText] = useState("");
  const [primaryNiche, setPrimaryNiche] = useState("");
  const [topicsOfInterest, setTopicsOfInterest] = useState<string[]>([]);
  const [topicsToAvoid, setTopicsToAvoid] = useState<string[]>([]);
  const [communicationStyle, setCommunicationStyle] = useState("");
  const [videosPerWeek, setVideosPerWeek] = useState(2);
  const [primaryGoal, setPrimaryGoal] = useState("authority_building");
  const [changeSummary, setChangeSummary] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (activeVersion) {
      const niche = activeVersion.niche_data as Record<string, unknown>;
      const personality = activeVersion.personality_data as Record<string, unknown>;
      const constraints = activeVersion.constraints_data as Record<string, unknown>;
      const goals = activeVersion.goals_data as Record<string, unknown>;

      setSummaryText(activeVersion.summary_text ?? "");
      setPrimaryNiche(String(niche.primary_niche ?? ""));
      setTopicsOfInterest(
        Array.isArray(niche.topics_of_interest) ? niche.topics_of_interest.map(String) : []
      );
      setTopicsToAvoid(
        Array.isArray(niche.topics_to_avoid) ? niche.topics_to_avoid.map(String) : []
      );
      setCommunicationStyle(String(personality.communication_style ?? ""));
      setVideosPerWeek(Number(constraints.videos_per_week ?? 2));
      setPrimaryGoal(String(goals.primary_goal ?? "authority_building"));
    }
  }, [activeVersion]);

  const editMutation = useMutation({
    mutationFn: editActivePersona,
    onSuccess: async (updated) => {
      queryClient.setQueryData(["active-persona"], updated);
      await queryClient.invalidateQueries({ queryKey: ["persona-history"] });
      router.push("/app/persona");
    },
    onError: (err) => {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save persona changes.");
    },
  });

  function handleSave(e: React.FormEvent): void {
    e.preventDefault();
    setErrorMsg(null);
    if (summaryText.trim().length < 10) {
      setErrorMsg("Summary must be at least 10 characters.");
      return;
    }
    void editMutation.mutateAsync({
      summary_text: summaryText.trim(),
      niche_data: {
        ...(activeVersion?.niche_data ?? {}),
        primary_niche: primaryNiche.trim(),
        topics_of_interest: topicsOfInterest,
        topics_to_avoid: topicsToAvoid,
      },
      personality_data: {
        ...(activeVersion?.personality_data ?? {}),
        communication_style: communicationStyle.trim(),
      },
      constraints_data: {
        ...(activeVersion?.constraints_data ?? {}),
        videos_per_week: videosPerWeek,
      },
      goals_data: {
        ...(activeVersion?.goals_data ?? {}),
        primary_goal: primaryGoal,
      },
      change_summary: changeSummary.trim() || "Manual persona update from editor",
    });
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-xl font-bold tracking-tight">Edit Active Persona</h1>
            <p className="text-sm text-muted-foreground">
              Saving creates a brand-new immutable PersonaVersion without modifying historical versions.
            </p>
          </div>
          <Link
            href="/app/persona"
            className="inline-flex h-9 items-center rounded-md border border-border px-3 text-sm font-medium hover:bg-muted"
          >
            Cancel
          </Link>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>
              {activeVersion
                ? `Editing Based on v${activeVersion.version_number}`
                : "Loading Persona..."}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSave} className="space-y-4">
              <div className="space-y-1">
                <label htmlFor="persona-summary" className="text-sm font-medium">
                  Positioning Summary
                </label>
                <textarea
                  id="persona-summary"
                  rows={3}
                  value={summaryText}
                  onChange={(e) => setSummaryText(e.target.value)}
                  className="w-full rounded-md border border-input bg-background p-3 text-sm"
                />
              </div>

              <div className="grid gap-4 md:grid-cols-2">
                <div className="space-y-1">
                  <label htmlFor="edit-primary-niche" className="text-sm font-medium">
                    Primary Niche
                  </label>
                  <input
                    id="edit-primary-niche"
                    value={primaryNiche}
                    onChange={(e) => setPrimaryNiche(e.target.value)}
                    className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                  />
                </div>

                <div className="space-y-1">
                  <label htmlFor="edit-comm-style" className="text-sm font-medium">
                    Communication Style
                  </label>
                  <input
                    id="edit-comm-style"
                    value={communicationStyle}
                    onChange={(e) => setCommunicationStyle(e.target.value)}
                    className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                  />
                </div>

                <div className="space-y-1">
                  <label htmlFor="edit-videos-week" className="text-sm font-medium">
                    Videos per Week
                  </label>
                  <input
                    id="edit-videos-week"
                    type="number"
                    min={1}
                    max={35}
                    value={videosPerWeek}
                    onChange={(e) => setVideosPerWeek(Number(e.target.value))}
                    className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                  />
                </div>

                <div className="space-y-1">
                  <label htmlFor="edit-primary-goal" className="text-sm font-medium">
                    Primary Goal
                  </label>
                  <select
                    id="edit-primary-goal"
                    value={primaryGoal}
                    onChange={(e) => setPrimaryGoal(e.target.value)}
                    className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                  >
                    <option value="follower_growth">Follower Growth</option>
                    <option value="engagement">Engagement</option>
                    <option value="brand_partnerships">Brand Partnerships</option>
                    <option value="lead_generation">Lead Generation</option>
                    <option value="product_sales">Product Sales</option>
                    <option value="community_building">Community Building</option>
                    <option value="authority_building">Authority Building</option>
                  </select>
                </div>
              </div>

              <TagInput
                id="edit-topics-interest"
                label="Topics of Interest"
                values={topicsOfInterest}
                onChange={setTopicsOfInterest}
              />

              <TagInput
                id="edit-topics-avoid"
                label="Topics to Avoid (Hard Restrictions)"
                values={topicsToAvoid}
                onChange={setTopicsToAvoid}
              />

              <div className="space-y-1">
                <label htmlFor="change-summary" className="text-sm font-medium">
                  Change Summary Note
                </label>
                <input
                  id="change-summary"
                  value={changeSummary}
                  onChange={(e) => setChangeSummary(e.target.value)}
                  placeholder="Describe why this persona version changed..."
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                />
              </div>

              {errorMsg && (
                <p role="alert" className="text-xs font-medium text-red-600">
                  {errorMsg}
                </p>
              )}

              <Button type="submit" disabled={editMutation.isPending}>
                {editMutation.isPending ? "Saving New Version..." : "Save as New Persona Version"}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
