import type { HealthResponse } from "@/types/health";
import type {
  LoginRequest,
  LogoutRequest,
  RefreshRequest,
  RegisterRequest,
  SessionRead,
  TokenResponse,
  UserRead,
} from "@/types/auth";

const DEFAULT_API_BASE_URL = "http://localhost:8000";

export function getApiBaseUrl() {
  return process.env.NEXT_PUBLIC_API_BASE_URL || DEFAULT_API_BASE_URL;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const response = await fetch(`${getApiBaseUrl()}/health`, {
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(`Health check failed with status ${response.status}`);
  }

  return response.json() as Promise<HealthResponse>;
}

async function parseError(response: Response) {
  const payload = (await response.json().catch(() => null)) as { detail?: string } | null;
  return payload?.detail ?? `Request failed with status ${response.status}`;
}

async function postJson<TResponse, TBody>(
  path: string,
  body: TBody,
  accessToken?: string,
): Promise<TResponse> {
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
    },
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    throw new Error(await parseError(response));
  }

  return response.json() as Promise<TResponse>;
}

export function register(payload: RegisterRequest): Promise<TokenResponse> {
  return postJson<TokenResponse, RegisterRequest>("/api/v1/auth/register", payload);
}

export function login(payload: LoginRequest): Promise<TokenResponse> {
  return postJson<TokenResponse, LoginRequest>("/api/v1/auth/login", payload);
}

export function refreshSession(payload: RefreshRequest): Promise<TokenResponse> {
  return postJson<TokenResponse, RefreshRequest>("/api/v1/auth/refresh", payload);
}

export function logout(payload: LogoutRequest, accessToken: string): Promise<{ revoked: boolean }> {
  return postJson<{ revoked: boolean }, LogoutRequest>("/api/v1/auth/logout", payload, accessToken);
}

export async function fetchMe(accessToken: string): Promise<UserRead> {
  const response = await fetch(`${getApiBaseUrl()}/api/v1/auth/me`, {
    headers: {
      Authorization: `Bearer ${accessToken}`,
    },
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(`Current user request failed with status ${response.status}`);
  }

  return response.json() as Promise<UserRead>;
}

export async function fetchSessions(accessToken: string): Promise<SessionRead[]> {
  const response = await fetch(`${getApiBaseUrl()}/api/v1/auth/sessions`, {
    headers: {
      Authorization: `Bearer ${accessToken}`,
    },
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(await parseError(response));
  }

  return response.json() as Promise<SessionRead[]>;
}

export async function revokeSession(accessToken: string, sessionId: string): Promise<void> {
  const response = await fetch(`${getApiBaseUrl()}/api/v1/auth/sessions/${sessionId}`, {
    method: "DELETE",
    headers: {
      Authorization: `Bearer ${accessToken}`,
    },
  });

  if (!response.ok) {
    throw new Error(await parseError(response));
  }
}
