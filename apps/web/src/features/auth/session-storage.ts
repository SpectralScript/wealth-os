import type { TokenResponse } from "@/types/auth";

export const ACCESS_TOKEN_KEY = "wealthquant.access_token";
export const REFRESH_TOKEN_KEY = "wealthquant.refresh_token";

export type StoredSession = {
  accessToken: string;
  refreshToken: string;
  refreshTokenHint: string;
};

type TokenPair = Pick<TokenResponse, "access_token" | "refresh_token">;

function getBrowserStorage(): Storage | null {
  if (typeof window === "undefined") {
    return null;
  }
  return window.localStorage;
}

export function clearStoredSession(storage: Storage | null = getBrowserStorage()) {
  if (!storage) {
    return;
  }
  storage.removeItem(ACCESS_TOKEN_KEY);
  storage.removeItem(REFRESH_TOKEN_KEY);
}

export function readStoredSession(storage: Storage | null = getBrowserStorage()): StoredSession | null {
  if (!storage) {
    return null;
  }

  const accessToken = storage.getItem(ACCESS_TOKEN_KEY);
  const refreshToken = storage.getItem(REFRESH_TOKEN_KEY);
  if (!accessToken || !refreshToken) {
    clearStoredSession(storage);
    return null;
  }

  return {
    accessToken,
    refreshToken,
    refreshTokenHint: refreshToken.slice(-8),
  };
}

export function writeStoredSession(tokens: TokenPair, storage: Storage | null = getBrowserStorage()) {
  if (!storage) {
    return;
  }
  storage.setItem(ACCESS_TOKEN_KEY, tokens.access_token);
  storage.setItem(REFRESH_TOKEN_KEY, tokens.refresh_token);
}
