"use client";

import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import {
  apiRequest,
  type AuthTokenResponse,
  type LoginRequest,
  type MeResponse,
  type OrganizationSummary,
  registerRefreshHandler,
  type SafeUserInfo,
  type SelectWorkspaceResponse,
  setActiveWorkspaceHeader,
  setInMemoryAuthToken,
} from "@/lib/api-client";

export interface AuthContextValue {
  loading: boolean;
  authenticated: boolean;
  user: SafeUserInfo | null;
  organizations: OrganizationSummary[];
  activeOrganizationId: string | null;
  activeWorkspaceId: string | null;
  effectivePermissions: string[];
  tenantEpoch: number;
  login: (payload: LoginRequest) => Promise<AuthTokenResponse>;
  logout: () => Promise<void>;
  logoutAll: () => Promise<void>;
  refreshSession: () => Promise<string | null>;
  reloadMe: () => Promise<void>;
  selectWorkspace: (workspaceId: string) => Promise<SelectWorkspaceResponse>;
  hasPermission: (permission: string) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function sanitizeRedirectPath(rawNext: string | null): string {
  if (!rawNext) return "/app";
  const trimmed = rawNext.trim();
  if (!trimmed.startsWith("/") || trimmed.startsWith("//") || trimmed.startsWith("/\\")) {
    return "/app";
  }
  return trimmed;
}

export function AuthProvider({
  children,
}: {
  children: React.ReactNode;
}): React.ReactElement {
  const [loading, setLoading] = useState(true);
  const [user, setUser] = useState<SafeUserInfo | null>(null);
  const [organizations, setOrganizations] = useState<OrganizationSummary[]>([]);
  const [activeOrganizationId, setActiveOrganizationId] = useState<string | null>(null);
  const [activeWorkspaceId, setActiveWorkspaceId] = useState<string | null>(null);
  const [effectivePermissions, setEffectivePermissions] = useState<string[]>([]);
  const [tenantEpoch, setTenantEpoch] = useState(0);

  const refreshInFlightRef = useRef<Promise<string | null> | null>(null);

  const clearAuthState = useCallback(() => {
    setInMemoryAuthToken(null);
    setActiveWorkspaceHeader(null);
    setUser(null);
    setOrganizations([]);
    setActiveOrganizationId(null);
    setActiveWorkspaceId(null);
    setEffectivePermissions([]);
    setTenantEpoch((prev) => prev + 1);
  }, []);

  const applyTokenPayload = useCallback((data: AuthTokenResponse | MeResponse) => {
    if ("access_token" in data) {
      setInMemoryAuthToken(data.access_token);
    }
    setUser(data.user);
    setOrganizations(data.organizations);
    setActiveOrganizationId(data.active_organization_id ?? null);
    setActiveWorkspaceId(data.active_workspace_id ?? null);
    setActiveWorkspaceHeader(data.active_workspace_id ?? null);
    setEffectivePermissions(data.effective_permissions);
  }, []);

  const refreshSession = useCallback(async (): Promise<string | null> => {
    if (refreshInFlightRef.current) {
      return refreshInFlightRef.current;
    }
    const promise = (async () => {
      try {
        const res = await apiRequest<AuthTokenResponse>("/api/v1/auth/refresh", {
          method: "POST",
          skipAuth: true,
          skipRefreshRetry: true,
        });
        applyTokenPayload(res);
        return res.access_token;
      } catch {
        clearAuthState();
        return null;
      } finally {
        refreshInFlightRef.current = null;
      }
    })();

    refreshInFlightRef.current = promise;
    return promise;
  }, [applyTokenPayload, clearAuthState]);

  useEffect(() => {
    registerRefreshHandler(refreshSession);
    return () => {
      registerRefreshHandler(null);
    };
  }, [refreshSession]);

  useEffect(() => {
    let active = true;
    (async () => {
      await refreshSession();
      if (active) {
        setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [refreshSession]);

  const login = useCallback(
    async (payload: LoginRequest): Promise<AuthTokenResponse> => {
      const res = await apiRequest<AuthTokenResponse>("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify(payload),
        skipAuth: true,
        skipRefreshRetry: true,
      });
      applyTokenPayload(res);
      setTenantEpoch((prev) => prev + 1);
      return res;
    },
    [applyTokenPayload]
  );

  const logout = useCallback(async (): Promise<void> => {
    try {
      await apiRequest("/api/v1/auth/logout", { method: "POST" });
    } finally {
      clearAuthState();
    }
  }, [clearAuthState]);

  const logoutAll = useCallback(async (): Promise<void> => {
    try {
      await apiRequest("/api/v1/auth/logout-all", { method: "POST" });
    } finally {
      clearAuthState();
    }
  }, [clearAuthState]);

  const reloadMe = useCallback(async (): Promise<void> => {
    const me = await apiRequest<MeResponse>("/api/v1/auth/me");
    applyTokenPayload(me);
  }, [applyTokenPayload]);

  const selectWorkspace = useCallback(
    async (workspaceId: string): Promise<SelectWorkspaceResponse> => {
      const res = await apiRequest<SelectWorkspaceResponse>(
        `/api/v1/workspaces/${workspaceId}/select`,
        { method: "POST" }
      );
      setActiveOrganizationId(res.organization.id);
      setActiveWorkspaceId(res.workspace.id);
      setActiveWorkspaceHeader(res.workspace.id);
      setEffectivePermissions(res.effective_permissions);
      setTenantEpoch((prev) => prev + 1);
      return res;
    },
    []
  );

  const hasPermission = useCallback(
    (permission: string) => effectivePermissions.includes(permission),
    [effectivePermissions]
  );

  return (
    <AuthContext.Provider
      value={{
        loading,
        authenticated: Boolean(user),
        user,
        organizations,
        activeOrganizationId,
        activeWorkspaceId,
        effectivePermissions,
        tenantEpoch,
        login,
        logout,
        logoutAll,
        refreshSession,
        reloadMe,
        selectWorkspace,
        hasPermission,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider.");
  }
  return ctx;
}
