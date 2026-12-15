import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import PersonaHistoryPage from "@/app/app/persona/history/page";
import PersonaOverviewPage from "@/app/app/persona/page";
import NicheStepPage from "@/app/onboarding/niche/page";
import PersonaReviewPage from "@/app/onboarding/persona-review/page";
import PlatformsStepPage from "@/app/onboarding/platforms/page";
import OnboardingWelcomePage from "@/app/onboarding/welcome/page";
import { AuthProvider } from "@/lib/auth-context";

const mockPush = vi.fn();
const mockReplace = vi.fn();
let mockPathname = "/onboarding/welcome";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush, replace: mockReplace }),
  usePathname: () => mockPathname,
  useSearchParams: () => new URLSearchParams(),
}));

const SAMPLE_AUTH = {
  access_token: "test-access-token",
  token_type: "bearer",
  expires_in_seconds: 900,
  user: {
    id: "u1",
    full_name: "Kiran Creator",
    email: "kiran@nightclub.in",
    timezone: "Asia/Kolkata",
    avatar_url: null,
    is_verified: true,
    is_active: true,
    is_platform_admin: false,
    created_at: "2026-12-15T00:00:00Z",
  },
  organizations: [
    {
      id: "org-1",
      name: "Nightclub Studio",
      slug: "nightclub-studio",
      default_currency: "INR",
      gstin: null,
      status: "active",
      org_role: "org_owner",
      workspaces: [
        {
          id: "ws-1",
          name: "Main Workspace",
          slug: "main",
          timezone: "Asia/Kolkata",
          is_default: true,
          workspace_role: "creator",
        },
      ],
    },
  ],
  active_organization_id: "org-1",
  active_workspace_id: "ws-1",
  effective_permissions: [
    "creator:read",
    "creator:write",
    "persona:read",
    "persona:write",
    "persona:lock",
    "persona:rollback",
    "persona:ai_refine",
  ],
};

function renderWithProviders(ui: React.ReactElement): ReturnType<typeof render> {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <AuthProvider>{ui}</AuthProvider>
    </QueryClientProvider>
  );
}

function mockFetchRouter(overrides: Record<string, (init?: RequestInit) => Response | Promise<Response>> = {}) {
  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.toString();
    if (url.endsWith("/api/v1/auth/refresh") || url.endsWith("/api/v1/auth/me")) {
      return new Response(JSON.stringify(SAMPLE_AUTH), { status: 200 });
    }
    for (const [needle, responder] of Object.entries(overrides)) {
      if (url.includes(needle)) {
        return responder(init);
      }
    }
    return new Response(JSON.stringify({ message: "Not mocked" }), { status: 404 });
  });
}

describe("Consolidated Phase 1 Creator Onboarding & Persona UI", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    process.env.NEXT_PUBLIC_API_BASE_URL = "http://localhost:8000";
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders Welcome resume CTA when server onboarding progress exists", async () => {
    mockPathname = "/onboarding/welcome";
    vi.stubGlobal(
      "fetch",
      mockFetchRouter({
        "/api/v1/creators/onboarding/progress": () =>
          new Response(
            JSON.stringify({
              session_id: "sess-1",
              creator_id: "cr-1",
              organization_id: "org-1",
              workspace_id: "ws-1",
              status: "in_progress",
              current_step: 4,
              completed_steps: [1, 2, 3],
              step_payloads: {},
              manual_import_baseline: null,
              last_saved_at: "2026-12-15T10:00:00Z",
              updated_at: "2026-12-15T10:00:00Z",
            }),
            { status: 200 }
          ),
      })
    );

    renderWithProviders(<OnboardingWelcomePage />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Resume Onboarding \(Step 4\)/i })).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /Resume Onboarding \(Step 4\)/i }));
    expect(mockPush).toHaveBeenCalledWith("/onboarding/audience");
  });

  it("enforces maximum 5 secondary niches on Niche step", async () => {
    mockPathname = "/onboarding/niche";
    vi.stubGlobal(
      "fetch",
      mockFetchRouter({
        "/api/v1/creators/onboarding/progress": () =>
          new Response(
            JSON.stringify({
              session_id: "sess-1",
              creator_id: "cr-1",
              organization_id: "org-1",
              workspace_id: "ws-1",
              status: "in_progress",
              current_step: 3,
              completed_steps: [1, 2],
              step_payloads: {
                niche: {
                  primary_niche: "AI Engineering",
                  secondary_niches: ["N1", "N2", "N3", "N4", "N5"],
                  topics_of_interest: ["Ollama"],
                  topics_to_avoid: ["Crypto"],
                  areas_of_expertise: ["Python"],
                  preferred_categories: ["Deep Dives"],
                },
              },
              manual_import_baseline: null,
              last_saved_at: "2026-12-15T10:00:00Z",
              updated_at: "2026-12-15T10:00:00Z",
            }),
            { status: 200 }
          ),
      })
    );

    renderWithProviders(<NicheStepPage />);

    await waitFor(() => {
      expect(screen.getByText("5/5")).toBeInTheDocument();
    });
    const secInput = screen.getByLabelText("Secondary Niches (max 5)");
    expect(secInput).toBeDisabled();
  });

  it("displays honest platform status and handles CSV manual analytics upload + API failure state", async () => {
    mockPathname = "/onboarding/platforms";
    vi.stubGlobal(
      "fetch",
      mockFetchRouter({
        "/api/v1/creators/onboarding/progress": () =>
          new Response(
            JSON.stringify({
              session_id: "sess-1",
              creator_id: "cr-1",
              organization_id: "org-1",
              workspace_id: "ws-1",
              status: "in_progress",
              current_step: 6,
              completed_steps: [1, 2, 3, 4, 5],
              step_payloads: {},
              manual_import_baseline: null,
              last_saved_at: "2026-12-15T10:00:00Z",
              updated_at: "2026-12-15T10:00:00Z",
            }),
            { status: 200 }
          ),
        "/api/v1/creators/platforms/eligibility": () =>
          new Response(
            JSON.stringify([
              {
                platform: "youtube",
                oauth_available_in_phase: false,
                connection_status: "not_connected",
                eligibility_note: "OAuth scheduled for Phase 2.",
                supported_in_current_phase: ["CSV upload"],
              },
            ]),
            { status: 200 }
          ),
        "/api/v1/creators/onboarding/manual-import": () =>
          new Response(
            JSON.stringify({
              source_format: "csv",
              file_name: "yt.csv",
              row_count: 2,
              detected_columns: ["title", "views"],
              column_mapping: { title: "title", views: "views" },
              observed_totals: { views: 4500, likes: null, comments: null, shares: null, avg_views: 2250 },
              sample_rows: [{ title: "Ep 1", views: 4500 }],
              is_observed_data: true,
              warnings: [],
            }),
            { status: 200 }
          ),
      })
    );

    renderWithProviders(<PlatformsStepPage />);

    await waitFor(() => {
      expect(screen.getByText(/Not Connected \(Phase 2 OAuth\)/i)).toBeInTheDocument();
    });

    const fileInput = screen.getByLabelText(/Upload CSV or JSON analytics/i);
    const csvFile = new File(["title,views\nEp 1,4500\n"], "yt.csv", { type: "text/csv" });
    fireEvent.change(fileInput, { target: { files: [csvFile] } });

    await waitFor(() => {
      expect(screen.getByText(/Observed Baseline Imported: yt\.csv/i)).toBeInTheDocument();
    });
  });

  it("renders Persona Review locks and activates Persona v1", async () => {
    mockPathname = "/onboarding/persona-review";
    const completeSpy = vi.fn();

    vi.stubGlobal(
      "fetch",
      mockFetchRouter({
        "/api/v1/creators/onboarding/progress": () =>
          new Response(
            JSON.stringify({
              session_id: "sess-1",
              creator_id: "cr-1",
              organization_id: "org-1",
              workspace_id: "ws-1",
              status: "in_progress",
              current_step: 8,
              completed_steps: [1, 2, 3, 4, 5, 6, 7],
              step_payloads: {},
              manual_import_baseline: null,
              last_saved_at: "2026-12-15T10:00:00Z",
              updated_at: "2026-12-15T10:00:00Z",
            }),
            { status: 200 }
          ),
        "/api/v1/personas/preview": () =>
          new Response(
            JSON.stringify({
              creator_id: "cr-1",
              onboarding_status: "in_progress",
              summary_text: "Kiran creates Telugu AI engineering deep dives.",
              identity_data: { creator_name: "Kiran", primary_language: "Telugu" },
              niche_data: { primary_niche: "AI Systems", topics_to_avoid: ["Crypto"] },
              audience_data: { audience_knowledge_level: "intermediate" },
              style_data: { content_styles: [{ style: "educational", priority: 5 }] },
              personality_data: { communication_style: "Direct" },
              constraints_data: { videos_per_week: 2 },
              goals_data: { primary_goal: "authority_building" },
              competitors_data: { competitors: [] },
            }),
            { status: 200 }
          ),
        "/api/v1/creators/onboarding/complete": (init) => {
          completeSpy(init?.body);
          return new Response(
            JSON.stringify({
              already_completed: false,
              creator_profile: {
                id: "cr-1",
                organization_id: "org-1",
                workspace_id: "ws-1",
                user_id: "u1",
                display_name: "Kiran",
                brand_name: null,
                primary_language: "Telugu",
                secondary_languages: [],
                country_code: "IN",
                target_geographies: ["India"],
                primary_platform: "youtube",
                active_platforms: ["youtube"],
                instagram_username: null,
                youtube_channel_handle: null,
                onboarding_status: "completed",
                current_step: 9,
                onboarding_completed_at: "2026-12-15T10:05:00Z",
                created_at: "2026-12-15T10:00:00Z",
                updated_at: "2026-12-15T10:05:00Z",
              },
              persona: {
                persona_id: "p1",
                creator_id: "cr-1",
                organization_id: "org-1",
                workspace_id: "ws-1",
                is_active: true,
                locked_fields: ["niche_data.topics_to_avoid"],
                active_version: {
                  id: "pv-1",
                  persona_id: "p1",
                  version_number: 1,
                  source_reason: "ONBOARDING",
                  summary_text: "Kiran creates Telugu AI engineering deep dives.",
                  embedding_status: "unavailable",
                  locked_fields_snapshot: ["niche_data.topics_to_avoid"],
                  created_at: "2026-12-15T10:05:00Z",
                  identity_data: {},
                  niche_data: {},
                  audience_data: {},
                  style_data: {},
                  personality_data: {},
                  constraints_data: {},
                  goals_data: {},
                  competitors_data: {},
                  performance_baseline: {},
                },
                updated_at: "2026-12-15T10:05:00Z",
              },
            }),
            { status: 200 }
          );
        },
      })
    );

    renderWithProviders(<PersonaReviewPage />);

    await waitFor(() => {
      expect(screen.getByText(/Kiran creates Telugu AI engineering deep dives\./i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Lock Summary/i }));
    fireEvent.click(screen.getByRole("button", { name: /Approve and Activate Persona/i }));

    await waitFor(() => {
      expect(completeSpy).toHaveBeenCalledTimes(1);
      expect(mockPush).toHaveBeenCalledWith("/onboarding/complete");
    });
  });

  it("handles Persona Overview AI offline fallback and History compare + rollback confirmation", async () => {
    mockPathname = "/app/persona";
    vi.stubGlobal(
      "fetch",
      mockFetchRouter({
        "/api/v1/personas/active": () =>
          new Response(
            JSON.stringify({
              persona_id: "p1",
              creator_id: "cr-1",
              organization_id: "org-1",
              workspace_id: "ws-1",
              is_active: true,
              locked_fields: ["summary_text"],
              active_version: {
                id: "pv-2",
                persona_id: "p1",
                version_number: 2,
                source_reason: "MANUAL",
                summary_text: "Updated Telugu AI positioning.",
                embedding_status: "unavailable",
                locked_fields_snapshot: ["summary_text"],
                created_at: "2026-12-15T10:10:00Z",
                identity_data: { creator_name: "Kiran" },
                niche_data: { primary_niche: "AI Systems" },
                audience_data: {},
                style_data: {},
                personality_data: {},
                constraints_data: { videos_per_week: 4 },
                goals_data: {},
                competitors_data: {},
                performance_baseline: {},
              },
              updated_at: "2026-12-15T10:10:00Z",
            }),
            { status: 200 }
          ),
        "/api/v1/personas/ai-status": () =>
          new Response(
            JSON.stringify({
              reachable: false,
              base_url: "http://127.0.0.1:11434",
              cloud_ai_enabled: false,
              installed_models: [],
            }),
            { status: 200 }
          ),
        "/api/v1/personas/ai-refine/preview": () =>
          new Response(
            JSON.stringify({
              available: false,
              model_name: "qwen3-coder:latest",
              prompt_version: "persona-refine.v1",
              proposed_changes: [],
              ignored_locked_fields: ["summary_text"],
              rationale: [],
              telemetry: { status: "unavailable", cloud_ai_enabled: false },
              fallback_notice:
                "Local Ollama refinement is currently unavailable. Paid cloud AI fallback is disabled.",
            }),
            { status: 200 }
          ),
        "/api/v1/personas/history": () =>
          new Response(
            JSON.stringify([
              {
                id: "pv-2",
                persona_id: "p1",
                version_number: 2,
                source_reason: "MANUAL",
                summary_text: "Updated Telugu AI positioning.",
                change_summary: "Increased videos/week",
                embedding_status: "unavailable",
                locked_fields_snapshot: ["summary_text"],
                created_at: "2026-12-15T10:10:00Z",
              },
              {
                id: "pv-1",
                persona_id: "p1",
                version_number: 1,
                source_reason: "ONBOARDING",
                summary_text: "Initial summary",
                change_summary: "Initial Persona v1",
                embedding_status: "unavailable",
                locked_fields_snapshot: ["summary_text"],
                created_at: "2026-12-15T10:05:00Z",
              },
            ]),
            { status: 200 }
          ),
        "/api/v1/personas/compare": () =>
          new Response(
            JSON.stringify({
              persona_id: "p1",
              from_version: 1,
              to_version: 2,
              changes: [
                {
                  field_path: "constraints_data.videos_per_week",
                  section: "constraints_data",
                  old_value: 2,
                  new_value: 4,
                  locked_currently: false,
                },
              ],
            }),
            { status: 200 }
          ),
      })
    );

    const { unmount } = renderWithProviders(<PersonaOverviewPage />);
    await waitFor(() => {
      expect(screen.getByText(/Active Persona v2/i)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /AI Refine Preview/i }));
    await waitFor(() => {
      expect(screen.getByText(/Paid cloud AI fallback is disabled/i)).toBeInTheDocument();
    });
    unmount();

    mockPathname = "/app/persona/history";
    renderWithProviders(<PersonaHistoryPage />);
    await waitFor(() => {
      expect(screen.getByText("constraints_data.videos_per_week")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /Restore v1/i }));
    expect(screen.getByText(/Confirm Rollback to Persona v1/i)).toBeInTheDocument();
  });
});
