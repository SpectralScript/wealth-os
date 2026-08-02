import type {
  LoginRequest,
  LogoutRequest,
  LogoutResponse,
  RefreshRequest,
  RegisterRequest,
  SessionRead,
  TokenResponse,
  UserRead,
} from "@/types/auth";

import { ApiClientError, getApiBaseUrl, getJson, postJson } from "./core";

export function register(payload: RegisterRequest): Promise<TokenResponse> {
  return postJson<TokenResponse, RegisterRequest>("/api/v1/auth/register", payload);
}

export function login(payload: LoginRequest): Promise<TokenResponse> {
  return postJson<TokenResponse, LoginRequest>("/api/v1/auth/login", payload);
}

export function refreshSession(payload: RefreshRequest): Promise<TokenResponse> {
  return postJson<TokenResponse, RefreshRequest>("/api/v1/auth/refresh", payload);
}

export function logout(payload: LogoutRequest, accessToken: string): Promise<LogoutResponse> {
  return postJson<LogoutResponse, LogoutRequest>("/api/v1/auth/logout", payload, accessToken);
}

export async function fetchMe(accessToken: string): Promise<UserRead> {
  const response = await fetch(`${getApiBaseUrl()}/api/v1/auth/me`, {
    headers: {
      Authorization: `Bearer ${accessToken}`,
    },
    cache: "no-store",
  });

  if (!response.ok) {
    throw await ApiClientError.fromResponse(response);
  }

  return response.json() as Promise<UserRead>;
}

export function fetchSessions(accessToken: string): Promise<SessionRead[]> {
  return getJson<SessionRead[]>("/api/v1/auth/sessions", accessToken);
}

export async function revokeSession(accessToken: string, sessionId: string): Promise<void> {
  const response = await fetch(`${getApiBaseUrl()}/api/v1/auth/sessions/${sessionId}`, {
    method: "DELETE",
    headers: {
      Authorization: `Bearer ${accessToken}`,
    },
  });

  if (!response.ok) {
    throw await ApiClientError.fromResponse(response);
  }
}
