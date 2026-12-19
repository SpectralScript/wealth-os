import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiClientError } from "@/lib/api/core";
import type { TokenResponse, UserRead } from "@/types/auth";

import { AuthProvider, getAccessTokenRefreshDelay, useSession } from "./session-context";

const apiMocks = vi.hoisted(() => ({
  fetchMe: vi.fn(),
  logout: vi.fn(),
  refreshSession: vi.fn(),
}));

vi.mock("@/lib/api/auth", () => apiMocks);

const user: UserRead = {
  id: "user-1",
  email: "investor@example.com",
  display_name: "个人投资者",
  is_active: true,
  roles: ["trader"],
  role_names: ["交易员"],
};

class MemoryStorage implements Storage {
  private readonly values = new Map<string, string>();

  get length() {
    return this.values.size;
  }

  clear() {
    this.values.clear();
  }

  getItem(key: string) {
    return this.values.get(key) ?? null;
  }

  key(index: number) {
    return Array.from(this.values.keys())[index] ?? null;
  }

  removeItem(key: string) {
    this.values.delete(key);
  }

  setItem(key: string, value: string) {
    this.values.set(key, value);
  }
}

function jwt(exp: number): string {
  const payload = window
    .btoa(JSON.stringify({ exp }))
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");
  return `header.${payload}.signature`;
}

function SessionProbe() {
  const session = useSession();
  return (
    <div>
      <span>{session.status}</span>
      <span>{session.accessToken}</span>
    </div>
  );
}

describe("AuthProvider 主动续期", () => {
  beforeEach(() => {
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      value: new MemoryStorage(),
    });
    apiMocks.fetchMe.mockReset();
    apiMocks.logout.mockReset();
    apiMocks.refreshSession.mockReset();
  });

  afterEach(() => {
    cleanup();
    vi.useRealTimers();
  });

  it("在 access token 到期前刷新并轮换本地 token", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-07-20T00:00:00.000Z"));
    const nowSeconds = Math.floor(Date.now() / 1000);
    const initialAccessToken = jwt(nowSeconds + 120);
    const refreshedAccessToken = jwt(nowSeconds + 3_600);
    window.localStorage.setItem("wealthquant.access_token", initialAccessToken);
    window.localStorage.setItem("wealthquant.refresh_token", "refresh-token-1");
    apiMocks.fetchMe.mockResolvedValue(user);
    apiMocks.refreshSession.mockResolvedValue({
      access_token: refreshedAccessToken,
      refresh_token: "refresh-token-2",
      token_type: "bearer",
      user,
    } satisfies TokenResponse);

    render(
      <AuthProvider>
        <SessionProbe />
      </AuthProvider>,
    );
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(screen.getByText("authenticated")).toBeTruthy();
    expect(apiMocks.refreshSession).not.toHaveBeenCalled();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(60_000);
    });

    expect(apiMocks.refreshSession).toHaveBeenCalledWith({
      refresh_token: "refresh-token-1",
    });
    expect(screen.getByText(refreshedAccessToken)).toBeTruthy();
    expect(window.localStorage.getItem("wealthquant.refresh_token")).toBe(
      "refresh-token-2",
    );
  });

  it("临时网络故障保留登录信息，重试验证成功后才显示工作区", async () => {
    window.localStorage.setItem("wealthquant.access_token", "access");
    window.localStorage.setItem("wealthquant.refresh_token", "refresh");
    apiMocks.fetchMe.mockRejectedValueOnce(new TypeError()).mockResolvedValueOnce(user);
    render(<AuthProvider><SessionProbe /></AuthProvider>);
    const retry = await screen.findByRole("button", { name: "重试" });
    expect(screen.queryByText("authenticated")).toBeNull();
    expect(apiMocks.refreshSession).not.toHaveBeenCalled();
    expect(window.localStorage.getItem("wealthquant.refresh_token")).toBe("refresh");
    fireEvent.click(retry);
    expect(await screen.findByText("authenticated")).toBeTruthy();
  });

  it("其他页面已更新登录信息时重新验证，忽略旧请求的失败", async () => {
    window.localStorage.setItem("wealthquant.access_token", "old-access");
    window.localStorage.setItem("wealthquant.refresh_token", "old-refresh");
    apiMocks.fetchMe.mockImplementationOnce(async () => {
      window.localStorage.setItem("wealthquant.access_token", "new-access");
      window.localStorage.setItem("wealthquant.refresh_token", "new-refresh");
      throw new TypeError();
    }).mockResolvedValueOnce(user);
    render(<AuthProvider><SessionProbe /></AuthProvider>);
    expect(await screen.findByText("new-access")).toBeTruthy();
    expect(apiMocks.refreshSession).not.toHaveBeenCalled();
  });

  it("验证及续期都明确拒绝后清除失效会话", async () => {
    window.localStorage.setItem("wealthquant.access_token", "expired");
    window.localStorage.setItem("wealthquant.refresh_token", "rejected");
    const rejected = await ApiClientError.fromResponse(new Response("{}", { status: 401 }));
    apiMocks.fetchMe.mockRejectedValueOnce(rejected);
    apiMocks.refreshSession.mockRejectedValueOnce(rejected);
    render(<AuthProvider><SessionProbe /></AuthProvider>);
    expect(await screen.findByText("anonymous")).toBeTruthy();
    expect(window.localStorage.getItem("wealthquant.refresh_token")).toBeNull();
  });

  it("无法解析的 token 不会触发紧密重试", () => {
    expect(getAccessTokenRefreshDelay("not-a-jwt", Date.now())).toBeNull();
  });
});
