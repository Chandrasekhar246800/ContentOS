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

// Consolidated Phase 1 — Creator Onboarding & Persona Engine types
export type CreatorProfileResponse = components["schemas"]["CreatorProfileResponse"];
export type CreateCreatorProfileRequest = components["schemas"]["CreateCreatorProfileRequest"];
export type UpdateCreatorProfileRequest = components["schemas"]["UpdateCreatorProfileRequest"];
export type PlatformEligibilityInfo = components["schemas"]["PlatformEligibilityInfo"];
export type OnboardingProgressResponse = components["schemas"]["OnboardingProgressResponse"];
export type SaveOnboardingStepRequest = components["schemas"]["SaveOnboardingStepRequest"];
export type OnboardingStepValidationResponse =
  components["schemas"]["OnboardingStepValidationResponse"];
export type ManualAnalyticsImportSummary = components["schemas"]["ManualAnalyticsImportSummary"];
export type CompleteOnboardingRequest = components["schemas"]["CompleteOnboardingRequest"];
export type CompleteOnboardingResponse = components["schemas"]["CompleteOnboardingResponse"];
export type ActivePersonaResponse = components["schemas"]["ActivePersonaResponse"];
export type PersonaVersionSummaryResponse = components["schemas"]["PersonaVersionSummaryResponse"];
export type PersonaVersionDetailResponse = components["schemas"]["PersonaVersionDetailResponse"];
export type EditPersonaRequest = components["schemas"]["EditPersonaRequest"];
export type LockFieldsRequest = components["schemas"]["LockFieldsRequest"];
export type PersonaCompareResponse = components["schemas"]["PersonaCompareResponse"];
export type PersonaDiffEntry = components["schemas"]["PersonaDiffEntry"];
export type RollbackPersonaRequest = components["schemas"]["RollbackPersonaRequest"];
export type AIRefinementPreviewResponse = components["schemas"]["AIRefinementPreviewResponse"];
export type ApproveAIRefinementRequest = components["schemas"]["ApproveAIRefinementRequest"];
export type OllamaHealthStatus = components["schemas"]["OllamaHealthStatus"];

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
  if (init.body && !(init.body instanceof FormData) && !reqHeaders.has("Content-Type")) {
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

// Phase 1 Creator Onboarding & Persona Engine client helpers
export function getMyCreatorProfile(): Promise<CreatorProfileResponse> {
  return apiRequest<CreatorProfileResponse>("/api/v1/creators/me");
}

export function getPlatformEligibility(): Promise<PlatformEligibilityInfo[]> {
  return apiRequest<PlatformEligibilityInfo[]>("/api/v1/creators/platforms/eligibility");
}

export function startOrResumeOnboarding(
  payload: { creator_profile_id?: string | null; initial_creator_name?: string | null } = {}
): Promise<OnboardingProgressResponse> {
  return apiRequest<OnboardingProgressResponse>("/api/v1/creators/onboarding/start", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getOnboardingProgress(): Promise<OnboardingProgressResponse> {
  return apiRequest<OnboardingProgressResponse>("/api/v1/creators/onboarding/progress");
}

export function saveOnboardingStep(payload: {
  step_key: SaveOnboardingStepRequest["step_key"];
  payload: Record<string, unknown>;
  mark_completed?: boolean;
}): Promise<OnboardingProgressResponse> {
  return apiRequest<OnboardingProgressResponse>("/api/v1/creators/onboarding/steps", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function uploadManualAnalytics(file: File): Promise<ManualAnalyticsImportSummary> {
  const formData = new FormData();
  formData.append("file", file);
  return apiRequest<ManualAnalyticsImportSummary>("/api/v1/creators/onboarding/manual-import", {
    method: "POST",
    body: formData,
  });
}

export function completeOnboarding(
  payload: CompleteOnboardingRequest
): Promise<CompleteOnboardingResponse> {
  return apiRequest<CompleteOnboardingResponse>("/api/v1/creators/onboarding/complete", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getPersonaPreview(): Promise<Record<string, unknown>> {
  return apiRequest<Record<string, unknown>>("/api/v1/personas/preview");
}

export function getActivePersona(): Promise<ActivePersonaResponse> {
  return apiRequest<ActivePersonaResponse>("/api/v1/personas/active");
}

export function editActivePersona(payload: {
  identity_data?: Record<string, unknown> | null;
  niche_data?: Record<string, unknown> | null;
  audience_data?: Record<string, unknown> | null;
  style_data?: Record<string, unknown> | null;
  personality_data?: Record<string, unknown> | null;
  constraints_data?: Record<string, unknown> | null;
  goals_data?: Record<string, unknown> | null;
  competitors_data?: Record<string, unknown> | null;
  summary_text?: string | null;
  change_summary?: string | null;
}): Promise<ActivePersonaResponse> {
  return apiRequest<ActivePersonaResponse>("/api/v1/personas/active", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function lockPersonaFields(fields: string[]): Promise<ActivePersonaResponse> {
  return apiRequest<ActivePersonaResponse>("/api/v1/personas/lock", {
    method: "POST",
    body: JSON.stringify({ fields } satisfies LockFieldsRequest),
  });
}

export function unlockPersonaFields(fields: string[]): Promise<ActivePersonaResponse> {
  return apiRequest<ActivePersonaResponse>("/api/v1/personas/unlock", {
    method: "POST",
    body: JSON.stringify({ fields } satisfies LockFieldsRequest),
  });
}

export function getPersonaHistory(): Promise<PersonaVersionSummaryResponse[]> {
  return apiRequest<PersonaVersionSummaryResponse[]>("/api/v1/personas/history");
}

export function comparePersonaVersions(
  fromVersion: number,
  toVersion: number
): Promise<PersonaCompareResponse> {
  return apiRequest<PersonaCompareResponse>(
    `/api/v1/personas/compare?from_version=${fromVersion}&to_version=${toVersion}`
  );
}

export function rollbackPersona(payload: RollbackPersonaRequest): Promise<ActivePersonaResponse> {
  return apiRequest<ActivePersonaResponse>("/api/v1/personas/rollback", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function requestAIRefinementPreview(): Promise<AIRefinementPreviewResponse> {
  return apiRequest<AIRefinementPreviewResponse>("/api/v1/personas/ai-refine/preview", {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export function approveAIRefinement(payload: {
  summary_text?: string | null;
  proposed_updates?: Record<string, Record<string, unknown>>;
  change_summary?: string | null;
  telemetry?: Record<string, unknown> | null;
}): Promise<ActivePersonaResponse> {
  return apiRequest<ActivePersonaResponse>("/api/v1/personas/ai-refine/approve", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getLocalAIStatus(): Promise<OllamaHealthStatus> {
  return apiRequest<OllamaHealthStatus>("/api/v1/personas/ai-status");
}
