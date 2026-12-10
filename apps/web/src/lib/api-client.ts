import type { components } from "@contentos/api-contracts";
import { getPublicApiBaseUrl } from "@/lib/env";

export type HealthResponse = components["schemas"]["HealthResponse"];
export type ReadinessResponse = components["schemas"]["ReadinessResponse"];
export type SystemInfoResponse = components["schemas"]["SystemInfoResponse"];
export type ApiErrorPayload = components["schemas"]["ErrorResponse"];

export type RegisterRequest = components["schemas"]["RegisterRequest"];
export type RegisterResponse = components["schemas"]["RegisterResponse"];
export type LoginRequest = components["schemas"]["LoginRequest"];
export type AuthTokenResponse = components["schemas"]["AuthTokenResponse"];
export type MeResponse = components["schemas"]["MeResponse"];
export type SafeUserInfo = components["schemas"]["SafeUserInfo"];
export type OrganizationSummary = components["schemas"]["OrganizationSummary"];
export type WorkspaceSummary = components["schemas"]["WorkspaceSummary"];
export type MessageResponse = components["schemas"]["MessageResponse"];
export type UserProfileUpdateRequest = components["schemas"]["UserProfileUpdateRequest"];
export type ChangePasswordRequest = components["schemas"]["ChangePasswordRequest"];
export type UserSessionResponse = components["schemas"]["UserSessionResponse"];
export type OrganizationResponse = components["schemas"]["OrganizationResponse"];
export type UpdateOrganizationRequest = components["schemas"]["UpdateOrganizationRequest"];
export type WorkspaceResponse = components["schemas"]["WorkspaceResponse"];
export type CreateWorkspaceRequest = components["schemas"]["CreateWorkspaceRequest"];
export type UpdateWorkspaceRequest = components["schemas"]["UpdateWorkspaceRequest"];
export type SelectWorkspaceResponse = components["schemas"]["SelectWorkspaceResponse"];
export type OrganizationMemberResponse = components["schemas"]["OrganizationMemberResponse"];
export type UpdateMemberRoleRequest = components["schemas"]["UpdateMemberRoleRequest"];
export type CreateInvitationRequest = components["schemas"]["CreateInvitationRequest"];
export type InvitationResponse = components["schemas"]["InvitationResponse"];
export type AcceptInvitationResponse = components["schemas"]["AcceptInvitationResponse"];
export type AuditLogListResponse = components["schemas"]["AuditLogListResponse"];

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

// In-memory token & context accessor registered by AuthProvider (never persisted to storage)
let inMemoryAccessToken: string | null = null;
let activeWorkspaceId: string | null = null;
let refreshHandler: (() => Promise<string | null>) | null = null;

export function setInMemoryAuthToken(token: string | null): void {
  inMemoryAccessToken = token;
}

export function getInMemoryAuthToken(): string | null {
  return inMemoryAccessToken;
}

export function setActiveWorkspaceHeader(workspaceId: string | null): void {
  activeWorkspaceId = workspaceId;
}

export function registerRefreshHandler(handler: (() => Promise<string | null>) | null): void {
  refreshHandler = handler;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit & {
    baseUrl?: string;
    skipAuth?: boolean;
    skipRefreshRetry?: boolean;
    workspaceId?: string | null;
  } = {}
): Promise<T> {
  const {
    baseUrl,
    headers,
    skipAuth = false,
    skipRefreshRetry = false,
    workspaceId,
    ...init
  } = options;
  const resolvedBase = (baseUrl ?? getPublicApiBaseUrl()).replace(/\/+$/, "");
  const url = `${resolvedBase}${path}`;

  const reqHeaders = new Headers(headers);
  reqHeaders.set("Accept", "application/json");
  if (init.body && !reqHeaders.has("Content-Type")) {
    reqHeaders.set("Content-Type", "application/json");
  }
  if (!skipAuth && inMemoryAccessToken) {
    reqHeaders.set("Authorization", `Bearer ${inMemoryAccessToken}`);
  }
  const effectiveWs = workspaceId !== undefined ? workspaceId : activeWorkspaceId;
  if (!skipAuth && effectiveWs && !reqHeaders.has("X-Workspace-Id")) {
    reqHeaders.set("X-Workspace-Id", effectiveWs);
  }

  let response = await fetch(url, {
    ...init,
    headers: reqHeaders,
    credentials: "include",
    cache: "no-store",
  });

  if (
    response.status === 401 &&
    !skipAuth &&
    !skipRefreshRetry &&
    refreshHandler &&
    !path.startsWith("/api/v1/auth/login") &&
    !path.startsWith("/api/v1/auth/refresh")
  ) {
    const freshToken = await refreshHandler();
    if (freshToken) {
      reqHeaders.set("Authorization", `Bearer ${freshToken}`);
      response = await fetch(url, {
        ...init,
        headers: reqHeaders,
        credentials: "include",
        cache: "no-store",
      });
    }
  }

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
  return apiRequest<HealthResponse>("/healthz", { baseUrl, skipAuth: true });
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
  return apiRequest<SystemInfoResponse>("/api/v1/system/info", { baseUrl, skipAuth: true });
}
