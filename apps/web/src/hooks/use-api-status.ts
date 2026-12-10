"use client";

import { useCallback, useEffect, useState } from "react";
import {
  fetchHealth,
  fetchReadiness,
  fetchSystemInfo,
  type HealthResponse,
  type ReadinessResponse,
  type SystemInfoResponse,
} from "@/lib/api-client";

export interface ApiStatusState {
  loading: boolean;
  error: string | null;
  health: HealthResponse | null;
  readiness: ReadinessResponse | null;
  readinessStatusCode: number | null;
  systemInfo: SystemInfoResponse | null;
  refresh: () => Promise<void>;
}

export function useApiStatus(): ApiStatusState {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null);
  const [readinessStatusCode, setReadinessStatusCode] = useState<number | null>(null);
  const [systemInfo, setSystemInfo] = useState<SystemInfoResponse | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [healthRes, readinessRes, infoRes] = await Promise.all([
        fetchHealth(),
        fetchReadiness(),
        fetchSystemInfo(),
      ]);
      setHealth(healthRes);
      setReadiness(readinessRes.payload);
      setReadinessStatusCode(readinessRes.statusCode);
      setSystemInfo(infoRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to reach backend API.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return {
    loading,
    error,
    health,
    readiness,
    readinessStatusCode,
    systemInfo,
    refresh,
  };
}
