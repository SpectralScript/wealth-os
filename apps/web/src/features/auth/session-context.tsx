"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { fetchMe, logout, refreshSession } from "@/lib/api-client";
import type { TokenResponse, UserRead } from "@/types/auth";

import {
  clearStoredSession,
  readStoredSession,
  type StoredSession,
  writeStoredSession,
} from "./session-storage";

type SessionStatus = "loading" | "authenticated" | "anonymous";

type SessionContextValue = {
  accessToken: string | null;
  currentRefreshTokenHint: string | null;
  refreshToken: string | null;
  signIn: (tokens: TokenResponse) => void;
  signOut: () => Promise<void>;
  status: SessionStatus;
  user: UserRead | null;
};

const SessionContext = createContext<SessionContextValue | null>(null);

type AuthProviderProps = {
  children: React.ReactNode;
};

function sessionFromTokens(tokens: TokenResponse): StoredSession {
  return {
    accessToken: tokens.access_token,
    refreshToken: tokens.refresh_token,
    refreshTokenHint: tokens.refresh_token.slice(-8),
  };
}

export function AuthProvider({ children }: AuthProviderProps) {
  const [status, setStatus] = useState<SessionStatus>("loading");
  const [user, setUser] = useState<UserRead | null>(null);
  const [storedSession, setStoredSession] = useState<StoredSession | null>(null);

  const clearSession = useCallback(() => {
    clearStoredSession();
    setStoredSession(null);
    setUser(null);
    setStatus("anonymous");
  }, []);

  const signIn = useCallback((tokens: TokenResponse) => {
    writeStoredSession(tokens);
    setStoredSession(sessionFromTokens(tokens));
    setUser(tokens.user);
    setStatus("authenticated");
  }, []);

  const signOut = useCallback(async () => {
    const activeSession = storedSession ?? readStoredSession();
    if (activeSession) {
      const payload = {
        refresh_token: activeSession.refreshToken,
      };
      await logout(payload, activeSession.accessToken).catch(async () => {
        const refreshed = await refreshSession(payload);
        await logout(
          {
            refresh_token: refreshed.refresh_token,
          },
          refreshed.access_token,
        );
      }).catch(() => null);
    }
    clearSession();
  }, [clearSession, storedSession]);

  useEffect(() => {
    let cancelled = false;

    async function bootstrap() {
      const session = readStoredSession();
      if (!session) {
        if (!cancelled) {
          clearSession();
        }
        return;
      }

      try {
        const currentUser = await fetchMe(session.accessToken);
        if (!cancelled) {
          setStoredSession(session);
          setUser(currentUser);
          setStatus("authenticated");
        }
      } catch {
        try {
          const refreshed = await refreshSession({
            refresh_token: session.refreshToken,
          });
          if (!cancelled) {
            writeStoredSession(refreshed);
            setStoredSession(sessionFromTokens(refreshed));
            setUser(refreshed.user);
            setStatus("authenticated");
          }
        } catch {
          if (!cancelled) {
            clearSession();
          }
        }
      }
    }

    void bootstrap();

    return () => {
      cancelled = true;
    };
  }, [clearSession]);

  const value = useMemo<SessionContextValue>(
    () => ({
      accessToken: storedSession?.accessToken ?? null,
      currentRefreshTokenHint: storedSession?.refreshTokenHint ?? null,
      refreshToken: storedSession?.refreshToken ?? null,
      signIn,
      signOut,
      status,
      user,
    }),
    [signIn, signOut, status, storedSession, user],
  );

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession() {
  const value = useContext(SessionContext);
  if (!value) {
    throw new Error("useSession must be used within AuthProvider.");
  }
  return value;
}
