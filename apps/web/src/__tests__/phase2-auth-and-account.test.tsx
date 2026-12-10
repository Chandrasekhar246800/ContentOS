import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import TeamMembersPage from "@/app/app/account/team/page";
import LoginPage from "@/app/login/page";
import RegisterPage from "@/app/register/page";
import { AppShell } from "@/components/app-shell";
import { getInMemoryAuthToken, setInMemoryAuthToken } from "@/lib/api-client";
import { AuthProvider, sanitizeRedirectPath, useAuth } from "@/lib/auth-context";

const mockReplace = vi.fn();
let mockPathname = "/app";
let mockSearchParams = new URLSearchParams();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mockReplace, push: vi.fn() }),
  usePathname: () => mockPathname,
  useSearchParams: () => mockSearchParams,
}));

const SAMPLE_AUTH_RESPONSE = {
  access_token: "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.test.sig",
  token_type: "bearer",
  expires_in_seconds: 900,
  user: {
    id: "user-1",
    full_name: "Aarav Creator",
    email: "aarav@nightclub.in",
    timezone: "Asia/Kolkata",
    avatar_url: null,
    is_verified: true,
    is_active: true,
    is_platform_admin: false,
    created_at: "2026-12-10T00:00:00Z",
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
          organization_id: "org-1",
          name: "Main Workspace",
          slug: "main",
          timezone: "Asia/Kolkata",
          is_default: true,
          status: "active",
          workspace_role: "creator",
        },
        {
          id: "ws-2",
          organization_id: "org-1",
          name: "Telugu Shorts",
          slug: "telugu-shorts",
          timezone: "Asia/Kolkata",
          is_default: false,
          status: "active",
          workspace_role: "creator",
        },
      ],
    },
  ],
  active_organization_id: "org-1",
  active_workspace_id: "ws-1",
  effective_permissions: [
    "organization:read",
    "workspace:read",
    "team:read",
    "team:invite",
    "team:manage_roles",
    "team:revoke",
  ],
};

function makeJsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("Phase 2 Auth & Multi-Tenancy Frontend", () => {
  beforeEach(() => {
    mockReplace.mockReset();
    mockPathname = "/app";
    mockSearchParams = new URLSearchParams();
    setInMemoryAuthToken(null);
    window.localStorage.clear();
    window.sessionStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("sanitizes open redirect paths safely", () => {
    expect(sanitizeRedirectPath(null)).toBe("/app");
    expect(sanitizeRedirectPath("https://evil.com")).toBe("/app");
    expect(sanitizeRedirectPath("//evil.com")).toBe("/app");
    expect(sanitizeRedirectPath("/\\evil")).toBe("/app");
    expect(sanitizeRedirectPath("/app/account/team")).toBe("/app/account/team");
  });

  it("keeps tokens in memory only and deduplicates concurrent refresh calls", async () => {
    let refreshCalls = 0;
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/refresh")) {
        refreshCalls += 1;
        return makeJsonResponse(SAMPLE_AUTH_RESPONSE, 200);
      }
      if (url.endsWith("/api/v1/workspaces/ws-2/select")) {
        const org0 = SAMPLE_AUTH_RESPONSE.organizations[0];
        return makeJsonResponse({
          organization: org0,
          workspace: org0?.workspaces[1],
          org_role: "org_owner",
          workspace_role: "creator",
          effective_permissions: SAMPLE_AUTH_RESPONSE.effective_permissions,
        });
      }
      return makeJsonResponse({ message: "ok" });
    });
    vi.stubGlobal("fetch", fetchMock);

    function Probe(): React.ReactElement {
      const auth = useAuth();
      return (
        <div>
          <span data-testid="ws">{auth.activeWorkspaceId ?? "none"}</span>
          <span data-testid="epoch">{auth.tenantEpoch}</span>
          <button type="button" onClick={() => void Promise.all([auth.refreshSession(), auth.refreshSession()])}>
            ConcurrentRefresh
          </button>
          <button type="button" onClick={() => void auth.selectWorkspace("ws-2")}>
            SwitchWS
          </button>
        </div>
      );
    }

    render(
      <AuthProvider>
        <Probe />
      </AuthProvider>
    );

    await waitFor(() => expect(screen.getByTestId("ws")).toHaveTextContent("ws-1"));
    expect(refreshCalls).toBe(1);
    expect(getInMemoryAuthToken()).toBe(SAMPLE_AUTH_RESPONSE.access_token);
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);

    fireEvent.click(screen.getByText("ConcurrentRefresh"));
    await waitFor(() => expect(refreshCalls).toBe(2));

    const prevEpoch = Number(screen.getByTestId("epoch").textContent);
    fireEvent.click(screen.getByText("SwitchWS"));
    await waitFor(() => expect(screen.getByTestId("ws")).toHaveTextContent("ws-2"));
    expect(Number(screen.getByTestId("epoch").textContent)).toBeGreaterThan(prevEpoch);
  });

  it("submits LoginPage form, redirects safely, and exposes unverified resend option", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/refresh")) {
        return makeJsonResponse({ error_code: "HTTP_401", message: "No cookie" }, 401);
      }
      if (url.endsWith("/api/v1/auth/login")) {
        return makeJsonResponse(
          { error_code: "HTTP_403", message: "Email verification required before signing in." },
          403
        );
      }
      return makeJsonResponse({ message: "Verification link sent." }, 200);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <AuthProvider>
        <LoginPage />
      </AuthProvider>
    );

    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "aarav@nightclub.in" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "CreatorStrong!2026" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("verification required"));
    fireEvent.click(screen.getByText("Resend verification email"));
    await waitFor(() => expect(screen.getByText("Verification link sent.")).toBeInTheDocument());
  });

  it("validates password confirmation on RegisterPage and renders confirmation state", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/refresh")) {
        return makeJsonResponse({ error_code: "HTTP_401", message: "No cookie" }, 401);
      }
      if (url.endsWith("/api/v1/auth/register")) {
        return makeJsonResponse(
          {
            message: "Registration successful.",
            user: SAMPLE_AUTH_RESPONSE.user,
            organization_id: "org-1",
            default_workspace_id: "ws-1",
            email_verification_required: true,
          },
          201
        );
      }
      return makeJsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <AuthProvider>
        <RegisterPage />
      </AuthProvider>
    );

    fireEvent.change(screen.getByLabelText("Full name"), { target: { value: "Aarav Creator" } });
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "aarav@nightclub.in" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "CreatorStrong!2026" } });
    fireEvent.change(screen.getByLabelText("Confirm password"), { target: { value: "Mismatch!2026" } });
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    await waitFor(() => expect(screen.getByText("Passwords do not match.")).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText("Confirm password"), {
      target: { value: "CreatorStrong!2026" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    await waitFor(() =>
      expect(screen.getByText("Account created")).toBeInTheDocument()
    );
  });

  it("redirects unauthenticated visitors in AppShell and renders TeamMembersPage RBAC permissions", async () => {
    // 1. Unauthenticated AppShell redirects to /login?next=...
    const unauthFetch = vi.fn(async () =>
      makeJsonResponse({ error_code: "HTTP_401", message: "No cookie" }, 401)
    );
    vi.stubGlobal("fetch", unauthFetch);

    render(
      <AuthProvider>
        <AppShell>
          <div>Private Dashboard</div>
        </AppShell>
      </AuthProvider>
    );
    await waitFor(() =>
      expect(mockReplace).toHaveBeenCalledWith("/login?next=%2Fapp")
    );

    // 2. Viewer without team:read sees Access Restricted on TeamMembersPage
    const viewerAuth = {
      ...SAMPLE_AUTH_RESPONSE,
      organizations: [
        {
          ...SAMPLE_AUTH_RESPONSE.organizations[0],
          org_role: "member",
        },
      ],
      effective_permissions: ["organization:read", "workspace:read"],
    };
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        if (String(input).endsWith("/api/v1/auth/refresh")) {
          return makeJsonResponse(viewerAuth, 200);
        }
        return makeJsonResponse({});
      })
    );

    render(
      <AuthProvider>
        <TeamMembersPage />
      </AuthProvider>
    );
    await waitFor(() => expect(screen.getByText("Access Restricted")).toBeInTheDocument());
  });
});
