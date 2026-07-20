const DEFAULT_API_BASE_URL = "http://localhost:8000";

const errorMessages: Record<string, string> = {
  "Email is already registered.": "该邮箱已注册。",
  "Email already registered.": "该邮箱已注册。",
  "Invalid email or password.": "邮箱或密码不正确。",
  "Invalid refresh token.": "刷新会话已失效，请重新登录。",
  "Invalid token.": "登录状态已失效，请重新登录。",
  "Session not found.": "未找到该登录会话。",
  "无效的访问令牌。": "登录状态已失效，请重新登录。",
  "无效的刷新令牌。": "刷新会话已失效，请重新登录。",
};

export function createRequestId(): string {
  if (typeof globalThis.crypto?.randomUUID === "function") {
    return globalThis.crypto.randomUUID();
  }
  return `web-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export function getApiBaseUrl() {
  return process.env.NEXT_PUBLIC_API_BASE_URL || DEFAULT_API_BASE_URL;
}

export async function parseError(response: Response) {
  const payload = (await response.json().catch(() => null)) as Record<string, unknown> | null;
  const detail = formatApiErrorDetail(payload?.detail);
  if (detail) {
    return errorMessages[detail] ?? detail;
  }
  const message = typeof payload?.message === "string" ? payload.message : null;
  return message ? (errorMessages[message] ?? message) : `请求失败，状态码 ${response.status}`;
}

function formatApiErrorDetail(detail: unknown): string | null {
  if (typeof detail === "string") {
    return detail;
  }
  if (Array.isArray(detail)) {
    const messages = detail.map(formatValidationIssue).filter(Boolean);
    return messages.length ? messages.join("；") : null;
  }
  const issue = formatValidationIssue(detail);
  return issue || null;
}

function formatValidationIssue(issue: unknown): string {
  if (!isRecord(issue)) {
    return "";
  }
  const message = typeof issue.msg === "string" ? issue.msg : null;
  if (!message) {
    return "";
  }
  const field = formatValidationLocation(issue.loc);
  return field ? `${field}：${message}` : message;
}

function formatValidationLocation(location: unknown): string {
  if (!Array.isArray(location)) {
    return "";
  }
  return location
    .filter((part) => part !== "body" && part !== "query" && part !== "path")
    .map((part) => String(part))
    .join(".");
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

export function authHeaders(accessToken?: string | null): HeadersInit {
  return accessToken ? { Authorization: `Bearer ${accessToken}` } : {};
}

export async function getJson<TResponse>(
  path: string,
  accessToken?: string | null,
): Promise<TResponse> {
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    headers: authHeaders(accessToken),
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(await parseError(response));
  }

  return response.json() as Promise<TResponse>;
}

export async function postJson<TResponse, TBody>(
  path: string,
  body: TBody,
  accessToken?: string,
  extraHeaders?: Record<string, string>,
): Promise<TResponse> {
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...extraHeaders,
    },
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    throw new Error(await parseError(response));
  }

  return response.json() as Promise<TResponse>;
}

export async function putJson<TResponse, TBody>(
  path: string,
  body: TBody,
  accessToken?: string,
): Promise<TResponse> {
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    method: "PUT",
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

export async function patchJson<TResponse, TBody>(
  path: string,
  body: TBody,
  accessToken?: string,
): Promise<TResponse> {
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    method: "PATCH",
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
