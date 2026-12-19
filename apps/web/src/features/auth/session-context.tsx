"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { ApiClientError } from "@/lib/api/core";
import { fetchMe, logout, refreshSession } from "@/lib/api/auth";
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
const ACCESS_TOKEN_REFRESH_SKEW_MS = 60_000;
const ACCESS_TOKEN_REFRESH_RETRY_MS = 60_000;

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

export function getAccessTokenRefreshDelay(
  accessToken: string,
  nowMs = Date.now(),
): number | null {
  const segments = accessToken.split(".");
  if (segments.length !== 3) {
    return null;
  }
  try {
    const normalized = segments[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = normalized.padEnd(
      normalized.length + ((4 - (normalized.length % 4)) % 4),
      "=",
    );
    const payload = JSON.parse(window.atob(padded)) as { exp?: unknown };
    if (typeof payload.exp !== "number" || !Number.isFinite(payload.exp)) {
      return null;
    }
    return Math.max(
      0,
      payload.exp * 1000 - nowMs - ACCESS_TOKEN_REFRESH_SKEW_MS,
    );
  } catch {
    return null;
  }
}

function isSessionRejected(error: unknown) {
  return error instanceof ApiClientError && (error.status === 401 || error.status === 403);
}

// 多个页面同时恢复时，只允许仍持有当前凭据的页面发起续期。
async function renewSession(session: StoredSession): Promise<TokenResponse | null> {
  const renew = async () => {
    if (readStoredSession()?.refreshToken !== session.refreshToken) return null;
    const tokens = await refreshSession({ refresh_token: session.refreshToken });
    if (readStoredSession()?.refreshToken !== session.refreshToken) return null;
    writeStoredSession(tokens);
    return tokens;
  };
  return navigator.locks ? navigator.locks.request("wealth-os-session-refresh", renew) : renew();
}

export function AuthProvider({ children }: AuthProviderProps) {
  const [status, setStatus] = useState<SessionStatus>("loading");
  const [user, setUser] = useState<UserRead | null>(null);
  const [storedSession, setStoredSession] = useState<StoredSession | null>(null);
  const [bootstrapFailed, setBootstrapFailed] = useState(false);
  const refreshInFlight = useRef<Promise<boolean> | null>(null);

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

  const refreshActiveSession = useCallback((): Promise<boolean> => {
    if (refreshInFlight.current) {
      return refreshInFlight.current;
    }
    const activeSession = readStoredSession();
    if (!activeSession) {
      return Promise.resolve(false);
    }
    const refreshRequest = renewSession(activeSession)
      .then((refreshed) => {
        if (!refreshed || readStoredSession()?.refreshToken !== refreshed.refresh_token) return false;
        setStoredSession(sessionFromTokens(refreshed));
        setUser(refreshed.user);
        setStatus("authenticated");
        return true;
      })
      .catch(() => false)
      .finally(() => {
        refreshInFlight.current = null;
      });
    refreshInFlight.current = refreshRequest;
    return refreshRequest;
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

    async function bootstrap(): Promise<void> {
      if (cancelled || bootstrapFailed) return;
      const session = readStoredSession();
      if (!session) {
        clearSession();
        return;
      }

      const changed = () => readStoredSession()?.refreshToken !== session.refreshToken;
      try {
        const currentUser = await fetchMe(session.accessToken);
        if (cancelled) return;
        if (changed()) return bootstrap();
        setStoredSession(session);
        setUser(currentUser);
        setStatus("authenticated");
      } catch (error) {
        if (cancelled) return;
        if (changed()) return bootstrap();
        if (!isSessionRejected(error)) {
          setBootstrapFailed(true);
          return;
        }
        try {
          const refreshed = await renewSession(session);
          if (cancelled) return;
          if (!refreshed || readStoredSession()?.refreshToken !== refreshed.refresh_token) return bootstrap();
          setStoredSession(sessionFromTokens(refreshed));
          setUser(refreshed.user);
          setStatus("authenticated");
        } catch (refreshError) {
          if (cancelled) return;
          if (changed()) return bootstrap();
          if (isSessionRejected(refreshError)) clearSession();
          else setBootstrapFailed(true);
        }
      }
    }

    void bootstrap();

    return () => {
      cancelled = true;
    };
  }, [bootstrapFailed, clearSession]);

  useEffect(() => {
    if (status !== "authenticated" || !storedSession) {
      return;
    }
    let disposed = false;
    let refreshTimer: number | undefined;

    const scheduleRefresh = (delayMs: number) => {
      window.clearTimeout(refreshTimer);
      refreshTimer = window.setTimeout(() => {
        void refreshActiveSession().then((refreshed) => {
          if (!disposed && !refreshed) {
            scheduleRefresh(ACCESS_TOKEN_REFRESH_RETRY_MS);
          }
        });
      }, delayMs);
    };
    const refreshDelay = getAccessTokenRefreshDelay(storedSession.accessToken);
    if (refreshDelay !== null) {
      scheduleRefresh(refreshDelay);
    }
    const refreshWhenActive = () => {
      if (document.visibilityState === "hidden") {
        return;
      }
      const activeSession = readStoredSession();
      if (!activeSession) {
        return;
      }
      const activeDelay = getAccessTokenRefreshDelay(activeSession.accessToken);
      if (activeDelay === 0) {
        scheduleRefresh(0);
      }
    };
    window.addEventListener("focus", refreshWhenActive);
    document.addEventListener("visibilitychange", refreshWhenActive);

    return () => {
      disposed = true;
      window.clearTimeout(refreshTimer);
      window.removeEventListener("focus", refreshWhenActive);
      document.removeEventListener("visibilitychange", refreshWhenActive);
    };
  }, [refreshActiveSession, status, storedSession]);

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

  if (bootstrapFailed) {
    return <main className="mx-auto max-w-lg p-6">
      <ApiErrorAlert error={null} fallbackTitle="暂时无法验证登录状态"
        fallbackMessage="请检查网络或稍后重试。" onRetry={() => setBootstrapFailed(false)} />
    </main>;
  }
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession() {
  const value = useContext(SessionContext);
  if (!value) {
    throw new Error("useSession must be used within AuthProvider.");
  }
  return value;
}
