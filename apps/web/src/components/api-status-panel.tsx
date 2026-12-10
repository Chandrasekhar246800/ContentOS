"use client";

import { RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useApiStatus } from "@/hooks/use-api-status";
import { getPublicApiBaseUrl } from "@/lib/env";

export function ApiStatusPanel(): React.ReactElement {
  const { loading, error, health, readiness, readinessStatusCode, systemInfo, refresh } =
    useApiStatus();
  const apiBaseUrl = getPublicApiBaseUrl();

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-3">
        <div>
          <CardTitle>Backend Connectivity</CardTitle>
          <p className="mt-1 text-xs text-muted-foreground">Target API: {apiBaseUrl}</p>
        </div>
        <Button
          variant="outline"
          onClick={() => void refresh()}
          disabled={loading}
          aria-label="Refresh API status"
        >
          <RefreshCw className={`mr-2 h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          {loading ? "Checking..." : "Refresh"}
        </Button>
      </CardHeader>

      <CardContent className="space-y-3 text-sm">
        {loading && !health && !error ? (
          <div className="space-y-2" role="status" aria-live="polite">
            <div className="h-4 w-48 animate-pulse rounded bg-muted" />
            <div className="h-4 w-64 animate-pulse rounded bg-muted" />
          </div>
        ) : null}

        {error ? (
          <div
            role="alert"
            className="rounded-md border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive"
          >
            API connection error: {error}
          </div>
        ) : null}

        {health ? (
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium">Liveness (/healthz):</span>
            <Badge variant="ok">{health.status}</Badge>
            <span className="text-xs text-muted-foreground">
              {health.service} v{health.version}
            </span>
          </div>
        ) : null}

        {readiness ? (
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-medium">Readiness (/readyz):</span>
              <Badge variant={readiness.status === "ready" ? "ok" : "error"}>
                {readiness.status} ({readinessStatusCode})
              </Badge>
            </div>
            <div className="grid grid-cols-3 gap-2 text-xs">
              <div className="rounded border border-border p-2">
                <div className="text-muted-foreground">PostgreSQL</div>
                <div className="mt-1 font-medium">{readiness.dependencies.database}</div>
              </div>
              <div className="rounded border border-border p-2">
                <div className="text-muted-foreground">pgvector</div>
                <div className="mt-1 font-medium">{readiness.dependencies.pgvector}</div>
              </div>
              <div className="rounded border border-border p-2">
                <div className="text-muted-foreground">Redis</div>
                <div className="mt-1 font-medium">{readiness.dependencies.redis}</div>
              </div>
            </div>
          </div>
        ) : null}

        {systemInfo ? (
          <div className="border-t border-border pt-3 text-xs text-muted-foreground">
            <div>
              Environment: <span className="font-medium text-foreground">{systemInfo.environment}</span>{" "}
              | Phase: <span className="font-medium text-foreground">{systemInfo.phase}</span>
            </div>
            <div className="mt-1">
              Planned Queues:{" "}
              <span className="font-mono text-foreground">{systemInfo.planned_queues.join(", ")}</span>
            </div>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
