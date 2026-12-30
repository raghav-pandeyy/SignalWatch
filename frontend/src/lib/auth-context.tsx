"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiRequest, Membership, TokenResponse, User } from "./api";

interface AuthState {
  user: User | null;
  accessToken: string | null;
  refreshToken: string | null;
  activeOrg: Membership | null;
  isLoading: boolean;
}

interface AuthContextValue extends AuthState {
  login: (email: string, password: string) => Promise<void>;
  register: (payload: {
    email: string;
    password: string;
    full_name: string;
    organization_name: string;
  }) => Promise<void>;
  logout: () => Promise<void>;
  setActiveOrgId: (orgId: string) => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

const STORAGE_KEY = "signalwatch_auth";

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<AuthState>({
    user: null,
    accessToken: null,
    refreshToken: null,
    activeOrg: null,
    isLoading: true,
  });

  const applySession = useCallback((data: TokenResponse) => {
    const activeOrg = data.user.memberships[0] ?? null;
    localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({
        accessToken: data.access_token,
        refreshToken: data.refresh_token,
        activeOrgId: activeOrg?.organization_id ?? null,
      })
    );
    setState({
      user: data.user,
      accessToken: data.access_token,
      refreshToken: data.refresh_token,
      activeOrg,
      isLoading: false,
    });
  }, []);

  useEffect(() => {
    const raw = typeof window !== "undefined" ? localStorage.getItem(STORAGE_KEY) : null;
    if (!raw) {
      setState((prev) => ({ ...prev, isLoading: false }));
      return;
    }

    let parsed: { accessToken?: string; refreshToken?: string; activeOrgId?: string } = {};
    try {
      parsed = JSON.parse(raw);
    } catch {
      localStorage.removeItem(STORAGE_KEY);
      setState((prev) => ({ ...prev, isLoading: false }));
      return;
    }

    if (!parsed.accessToken) {
      setState((prev) => ({ ...prev, isLoading: false }));
      return;
    }

    apiRequest<User>("/auth/me", { token: parsed.accessToken })
      .then((user) => {
        const activeOrg =
          user.memberships.find((m) => m.organization_id === parsed.activeOrgId) ??
          user.memberships[0] ??
          null;
        setState({
          user,
          accessToken: parsed.accessToken ?? null,
          refreshToken: parsed.refreshToken ?? null,
          activeOrg,
          isLoading: false,
        });
      })
      .catch(() => {
        localStorage.removeItem(STORAGE_KEY);
        setState({
          user: null,
          accessToken: null,
          refreshToken: null,
          activeOrg: null,
          isLoading: false,
        });
      });
  }, []);

  const login = useCallback(
    async (email: string, password: string) => {
      const data = await apiRequest<TokenResponse>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      applySession(data);
    },
    [applySession]
  );

  const register = useCallback(
    async (payload: {
      email: string;
      password: string;
      full_name: string;
      organization_name: string;
    }) => {
      const data = await apiRequest<TokenResponse>("/auth/register", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      applySession(data);
    },
    [applySession]
  );

  const logout = useCallback(async () => {
    if (state.accessToken && state.refreshToken) {
      try {
        await apiRequest<void>("/auth/logout", {
          method: "POST",
          token: state.accessToken,
          body: JSON.stringify({ refresh_token: state.refreshToken }),
        });
      } catch {
        // clear local session regardless
      }
    }
    localStorage.removeItem(STORAGE_KEY);
    setState({
      user: null,
      accessToken: null,
      refreshToken: null,
      activeOrg: null,
      isLoading: false,
    });
  }, [state.accessToken, state.refreshToken]);

  const setActiveOrgId = useCallback((orgId: string) => {
    setState((prev) => {
      const found = prev.user?.memberships.find((m) => m.organization_id === orgId) ?? prev.activeOrg;
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        try {
          const parsed = JSON.parse(raw);
          localStorage.setItem(STORAGE_KEY, JSON.stringify({ ...parsed, activeOrgId: orgId }));
        } catch {
          // ignore
        }
      }
      return { ...prev, activeOrg: found };
    });
  }, []);

  return (
    <AuthContext.Provider value={{ ...state, login, register, logout, setActiveOrgId }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
