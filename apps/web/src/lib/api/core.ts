const DEFAULT_API_BASE_URL = "http://localhost:8000";

const errorMessages: Record<string, string> = {
  "Not Found": "找不到所需内容。",
  "Forbidden": "当前账号没有权限执行这项操作。",
  "Unauthorized": "请登录后再试。",
  "Method Not Allowed": "当前页面不支持这项操作。",
  "Email is already registered.": "该邮箱已注册。",
  "Email already registered.": "该邮箱已注册。",
  "Invalid email or password.": "邮箱或密码不正确。",
  "Invalid refresh token.": "登录状态已过期，请重新登录。",
  "Invalid token.": "登录状态已失效，请重新登录。",
  "Session not found.": "未找到该登录会话。",
  "无效的访问令牌。": "登录状态已失效，请重新登录。",
  "无效的刷新令牌。": "登录状态已过期，请重新登录。",
};

export function localizeApiErrorMessage(message: string) {
  return Object.hasOwn(errorMessages, message) ? errorMessages[message] : message;
}

export function createRequestId(): string {
  if (typeof globalThis.crypto?.randomUUID === "function") {
    return globalThis.crypto.randomUUID();
  }
  return `web-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export function getApiBaseUrl() {
  if (typeof window !== "undefined") {
    return "/api-proxy";
  }
  return process.env.NEXT_PUBLIC_API_BASE_URL || DEFAULT_API_BASE_URL;
}

export type ApiErrorDetail = {
  category: string;
  code: string;
  diagnostics: Record<string, unknown>;
  message: string;
  request_id: string | null;
  retryable: boolean;
  suggestion: string;
  title: string;
};

export class ApiClientError extends Error {
  readonly category: string;
  readonly code: string;
  readonly diagnostics: Record<string, unknown>;
  readonly requestId: string | null;
  readonly retryable: boolean;
  readonly serverMessage: string;
  readonly status: number;
  readonly suggestion: string;
  readonly title: string;

  constructor(detail: ApiErrorDetail, status: number, displayMessage?: string) {
    super(localizeApiErrorMessage(displayMessage ?? detail.message));
    this.name = "ApiClientError";
    this.category = detail.category;
    this.code = detail.code;
    this.diagnostics = detail.diagnostics;
    this.requestId = detail.request_id;
    this.retryable = detail.retryable;
    this.serverMessage = detail.message;
    this.status = status;
    this.suggestion = detail.suggestion;
    this.title = detail.title;
  }

  get isPermissionDenied() {
    return this.status === 401 || this.status === 403 || this.category === "authorization";
  }

  static async fromResponse(response: Response) {
    const payload = (await response.json().catch(() => null)) as Record<string, unknown> | null;
    const canonical = isRecord(payload?.error) ? payload.error : null;
    const legacyDetail = isRecord(payload?.detail) ? payload.detail : null;
    const source = canonical ?? legacyDetail;
    const legacyMessage = formatApiErrorDetail(payload?.detail);
    const message =
      (typeof source?.message === "string" ? source.message : null) ??
      legacyMessage ??
      `请求失败，状态码 ${response.status}`;
    const code = typeof source?.code === "string" ? source.code : statusErrorCode(response.status);
    const category =
      typeof source?.category === "string" ? source.category : statusErrorCategory(response.status);
    const requestId =
      (typeof source?.request_id === "string" ? source.request_id : null) ??
      response.headers.get("X-Request-ID");
    const detail: ApiErrorDetail = {
      category,
      code,
      diagnostics: isRecord(source?.diagnostics) ? source.diagnostics : {},
      message,
      request_id: requestId,
      retryable:
        typeof source?.retryable === "boolean" ? source.retryable : response.status >= 500,
      suggestion:
        typeof source?.suggestion === "string"
          ? source.suggestion
          : "请检查填写内容，或稍后再试。",
      title:
        typeof source?.title === "string"
          ? source.title
          : response.status >= 500
            ? "请求未完成"
            : "请求内容有误",
    };
    return new ApiClientError(detail, response.status);
  }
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

function statusErrorCode(status: number) {
  if (status === 401 || status === 403) return "permission_denied";
  if (status === 404) return "resource_not_found";
  if (status === 409) return "conflict";
  if (status === 400 || status === 405 || status === 422) return "invalid_request";
  if (status >= 500) return "internal_error";
  return "request_failed";
}

function statusErrorCategory(status: number) {
  if (status === 401 || status === 403) return "authorization";
  if (status === 404) return "not_found";
  if (status === 409) return "conflict";
  if (status === 400 || status === 405 || status === 422) return "validation";
  if (status >= 500) return "internal";
  return "request";
}

export function authHeaders(accessToken?: string | null): HeadersInit {
  return accessToken ? { Authorization: `Bearer ${accessToken}` } : {};
}

export async function getJson<TResponse>(
  path: string,
  accessToken?: string | null,
  signal?: AbortSignal,
): Promise<TResponse> {
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    headers: authHeaders(accessToken),
    cache: "no-store",
    ...(signal ? { signal } : {}),
  });

  if (!response.ok) {
    throw await ApiClientError.fromResponse(response);
  }

  return response.json() as Promise<TResponse>;
}

export async function postJson<TResponse, TBody>(
  path: string,
  body: TBody,
  accessToken?: string,
  extraHeaders?: Record<string, string>,
  signal?: AbortSignal,
): Promise<TResponse> {
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    method: "POST",
    signal,
    headers: {
      "Content-Type": "application/json",
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...extraHeaders,
    },
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    throw await ApiClientError.fromResponse(response);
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
    throw await ApiClientError.fromResponse(response);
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
    throw await ApiClientError.fromResponse(response);
  }

  return response.json() as Promise<TResponse>;
}
