import type { components } from "@contentos/api-contracts";
import { getPublicApiBaseUrl } from "@/lib/env";

export type HealthResponse = components["schemas"]["HealthResponse"];
export type ReadinessResponse = components["schemas"]["ReadinessResponse"];
export type SystemInfoResponse = components["schemas"]["SystemInfoResponse"];
export type ApiErrorPayload = components["schemas"]["ErrorResponse"];

export class ApiClientError extends Error {
  readonly status: number;
  readonly errorCode: string;
  readonly correlationId: string | null;

  constructor(
    message: string,
    status: number,
    errorCode = "API_ERROR",
    correlationId: string | null = null
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.errorCode = errorCode;
    this.correlationId = correlationId;
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit & { baseUrl?: string } = {}
): Promise<T> {
  const { baseUrl, headers, ...init } = options;
  const resolvedBase = (baseUrl ?? getPublicApiBaseUrl()).replace(/\/+$/, "");
  const url = `${resolvedBase}${path}`;

  const response = await fetch(url, {
    ...init,
    headers: {
      Accept: "application/json",
      ...headers,
    },
    cache: "no-store",
  });

  const correlationId = response.headers.get("X-Correlation-ID");

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    let errorCode = `HTTP_${response.status}`;
    try {
      const body = (await response.json()) as Partial<ApiErrorPayload>;
      if (body.message) message = body.message;
      if (body.error_code) errorCode = body.error_code;
    } catch {
      // Ignore non-JSON error body
    }
    throw new ApiClientError(message, response.status, errorCode, correlationId);
  }

  return (await response.json()) as T;
}

export function fetchHealth(baseUrl?: string): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/healthz", { baseUrl });
}

export async function fetchReadiness(
  baseUrl?: string
): Promise<{ statusCode: number; payload: ReadinessResponse }> {
  const resolvedBase = (baseUrl ?? getPublicApiBaseUrl()).replace(/\/+$/, "");
  const response = await fetch(`${resolvedBase}/readyz`, {
    headers: { Accept: "application/json" },
    cache: "no-store",
  });
  const payload = (await response.json()) as ReadinessResponse;
  return { statusCode: response.status, payload };
}

export function fetchSystemInfo(baseUrl?: string): Promise<SystemInfoResponse> {
  return apiRequest<SystemInfoResponse>("/api/v1/system/info", { baseUrl });
}
