import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import HomePage from "@/app/page";

describe("HomePage (Phase 1 Foundation)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders ContentOS title and displays healthy API connectivity state", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/healthz")) {
        return new Response(
          JSON.stringify({ status: "ok", service: "contentos-api", version: "0.1.0" }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.endsWith("/readyz")) {
        return new Response(
          JSON.stringify({
            status: "ready",
            service: "contentos-api",
            dependencies: { database: "ok", pgvector: "ok", redis: "ok" },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(
        JSON.stringify({
          service: "contentos-api",
          version: "0.1.0",
          environment: "development",
          api_version: "v1",
          phase: "phase-1-foundation",
          planned_queues: [
            "ingestion",
            "analysis",
            "ai_eval",
            "analytics",
            "notifications",
            "finance_reminders",
          ],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<HomePage />);
    expect(screen.getByRole("heading", { name: "ContentOS" })).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText(/ready \(200\)/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/finance_reminders/)).toBeInTheDocument();
  });

  it("renders error alert when backend API is unreachable", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("Network failure")));
    render(<HomePage />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Network failure");
    });
  });
});
