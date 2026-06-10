import { render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchSessions: vi.fn(),
  revokeSession: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: vi.fn(),
  }),
}));

vi.mock("@/lib/api-client", () => apiMocks);

vi.mock("./session-context", () => ({
  useSession: () => ({
    accessToken: "access-token",
    currentRefreshTokenHint: "abcd1234",
    signOut: vi.fn(),
  }),
}));

import { SessionManagement } from "./session-management";

const session = {
  id: "session-1",
  refresh_token_hint: "abcd1234",
  user_agent: "SettingsBrowser/1.0",
  ip_address: "127.0.0.1",
  created_at: "2026-05-18T08:00:00Z",
  last_used_at: "2026-05-18T08:20:00Z",
  expires_at: "2099-05-18T08:00:00Z",
  revoked_at: null,
};

describe("SessionManagement", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchSessions.mockResolvedValue([session]);
  });

  it("用统一证据列表展示会话设备和有效期", async () => {
    render(<SessionManagement />);

    await waitFor(() => {
      expect(apiMocks.fetchSessions).toHaveBeenCalledWith("access-token");
    });

    const sessionFacts = screen.getByText("设备").closest("dl");
    expect(sessionFacts?.className).toContain("xl:grid-cols-5");
    expect(screen.getByText("过期时间").closest("dl")).toBe(sessionFacts);
  });

  it("没有登录会话时提供重新检查和账户安全入口", async () => {
    apiMocks.fetchSessions.mockResolvedValue([]);

    render(<SessionManagement />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无登录会话" })).toBeTruthy();
    });

    expect(screen.getByText("当前账号暂无登录会话。")).toBeTruthy();
    const recoveryActions = screen.getByRole("group", { name: "登录会话恢复路径" });
    expect(within(recoveryActions).getByRole("button", { name: "重新检查会话" })).toBeTruthy();
    expect(within(recoveryActions).getByRole("link", { name: "查看账户安全" }).getAttribute("href")).toBe(
      "/settings/account-security",
    );
  });
});
