import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { api, refreshAccessToken, setAccessToken, setSessionLostHandler } from "@/services/api";
import type { Me, SessionResponse } from "@/types/auth";

type Status = "loading" | "authenticated" | "anonymous";

interface AuthContextValue {
  status: Status;
  user: Me | null;
  /** Store a session returned by login/register. */
  acceptSession: (session: SessionResponse) => void;
  /** Restore a session from the refresh cookie (e.g. after Google sign-in). */
  restore: () => Promise<Me | null>;
  setUser: (user: Me) => void;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [user, setUserState] = useState<Me | null>(null);
  const queryClient = useQueryClient();

  const clear = useCallback(() => {
    setAccessToken(null);
    setUserState(null);
    setStatus("anonymous");
    queryClient.clear();
  }, [queryClient]);

  const restore = useCallback(async () => {
    const token = await refreshAccessToken();
    if (!token) {
      clear();
      return null;
    }
    try {
      const me = (await api.get<Me>("/auth/me")).data;
      setUserState(me);
      setStatus("authenticated");
      return me;
    } catch {
      clear();
      return null;
    }
  }, [clear]);

  useEffect(() => {
    setSessionLostHandler(clear);
    void restore();
    return () => setSessionLostHandler(null);
  }, [clear, restore]);

  const acceptSession = useCallback((session: SessionResponse) => {
    setAccessToken(session.access_token);
    setUserState(session.user);
    setStatus("authenticated");
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.post("/auth/logout");
    } finally {
      clear();
    }
  }, [clear]);

  const value = useMemo<AuthContextValue>(
    () => ({ status, user, acceptSession, restore, setUser: setUserState, logout }),
    [status, user, acceptSession, restore, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}

/** Where a signed-in user should land given their account state. */
export function homeFor(user: Me, next?: string | null): string {
  if (user.must_change_password) return "/set-password";
  if (!user.onboarding_completed) return "/onboarding";
  return safeNext(next) ?? "/dashboard";
}

export function safeNext(next: string | null | undefined): string | null {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : null;
}
