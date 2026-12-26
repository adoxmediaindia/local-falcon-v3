"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { ApiHttpError, isBackendConfigured } from "@/lib/api-client";
import {
  AuthSessionManager,
  type AuthState,
  type AuthStatus,
} from "@/lib/auth-session";
import { apiServices, type AuthUser } from "@/services/api";

interface AuthContextValue {
  status: AuthStatus;
  user: AuthUser | null;
  error: string | null;
  backendConfigured: boolean;
  login: (email: string, password: string) => Promise<AuthUser>;
  register: (name: string, email: string, password: string) => Promise<AuthUser>;
  logout: () => Promise<void>;
  refreshSession: () => Promise<AuthUser | null>;
  recheckSession: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function isUnauthorizedError(error: unknown): boolean {
  return error instanceof ApiHttpError && error.status === 401;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const manager = useMemo(
    () =>
      new AuthSessionManager({
        service: apiServices.auth,
        isConfigured: isBackendConfigured,
        isUnauthorizedError,
      }),
    []
  );

  const [state, setState] = useState<AuthState>({
    status: "loading",
    user: null,
    error: null,
    backendConfigured: isBackendConfigured(),
  });

  const recheckSession = useCallback(async () => {
    const resolved = await manager.resolveSession();
    setState(resolved);
  }, [manager]);

  useEffect(() => {
    let active = true;
    void manager.resolveSession().then((resolved) => {
      if (active) setState(resolved);
    });
    return () => {
      active = false;
    };
  }, [manager]);

  const login = useCallback(
    async (email: string, password: string): Promise<AuthUser> => {
      const session = await manager.login(email, password);
      setState({
        status: "authenticated",
        user: session.user,
        error: null,
        backendConfigured: true,
      });
      return session.user;
    },
    [manager]
  );

  const register = useCallback(
    async (name: string, email: string, password: string): Promise<AuthUser> => {
      const session = await manager.register(name, email, password);
      setState({
        status: "authenticated",
        user: session.user,
        error: null,
        backendConfigured: true,
      });
      return session.user;
    },
    [manager]
  );

  const logout = useCallback(async () => {
    try {
      await manager.logout();
    } finally {
      setState({
        status: "unauthenticated",
        user: null,
        error: null,
        backendConfigured: isBackendConfigured(),
      });
    }
  }, [manager]);

  const refreshSession = useCallback(async (): Promise<AuthUser | null> => {
    try {
      const session = await manager.refreshSession();
      setState({
        status: "authenticated",
        user: session.user,
        error: null,
        backendConfigured: true,
      });
      return session.user;
    } catch {
      setState({
        status: "unauthenticated",
        user: null,
        error: null,
        backendConfigured: isBackendConfigured(),
      });
      return null;
    }
  }, [manager]);

  const value = useMemo<AuthContextValue>(
    () => ({
      ...state,
      login,
      register,
      logout,
      refreshSession,
      recheckSession,
    }),
    [login, logout, recheckSession, refreshSession, register, state]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider.");
  }
  return ctx;
}
