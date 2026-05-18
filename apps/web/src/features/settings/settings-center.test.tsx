import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchSettingsOverview: vi.fn(),
  revokeSession: vi.fn(),
}));

const sessionMocks = vi.hoisted(() => ({
  currentRefreshTokenHint: "abcd1234",
  signOut: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: vi.fn(),
  }),
}));

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({
    accessToken: "access-token",
    currentRefreshTokenHint: sessionMocks.currentRefreshTokenHint,
    signOut: sessionMocks.signOut,
    user: {
      id: "user-1",
      email: "settings@example.com",
      display_name: "设置管理员",
      is_active: true,
      roles: ["admin"],
      role_names: ["管理员"],
    },
  }),
}));

vi.mock("@/lib/api-client", () => apiMocks);

import { NotificationProvider } from "@/components/ui/notification";

import { SettingsCenter } from "./settings-center";

function renderWithNotifications(ui: Parameters<typeof render>[0]) {
  return render(ui, { wrapper: NotificationProvider });
}

const settingsOverview = {
  user: {
    id: "user-1",
    email: "settings@example.com",
    display_name: "设置管理员",
    is_active: true,
    roles: ["admin"],
    role_names: ["管理员"],
  },
  summary: {
    active_account_count: 1,
    broker_connection_count: 1,
    active_session_count: 1,
    system_issue_count: 1,
    emergency_stop_active: false,
    live_trading_enabled: false,
  },
  accounts: [
    {
      id: "account-1",
      portfolio_id: "portfolio-1",
      portfolio_name: "稳健组合",
      name: "A 股现金账户",
      account_type: "cash",
      currency: "CNY",
      cash_balance: "120000.0000",
      available_cash: "80000.0000",
      created_at: "2026-05-18T08:00:00Z",
      updated_at: "2026-05-18T08:00:00Z",
    },
  ],
  broker_status: {
    live_trading_enabled: false,
    emergency_stop_active: false,
    connections: [
      {
        id: "broker-1",
        broker_type: "paper",
        environment: "sandbox",
        display_name: "Paper Sandbox",
        status: "connected",
        capabilities: { place_order: true },
        last_synced_at: "2026-05-18T08:30:00Z",
        created_at: "2026-05-18T08:00:00Z",
        updated_at: "2026-05-18T08:30:00Z",
      },
    ],
    safety_switches: [],
  },
  sessions: [
    {
      id: "session-1",
      refresh_token_hint: "abcd1234",
      user_agent: "SettingsBrowser/1.0",
      ip_address: "127.0.0.1",
      created_at: "2026-05-18T08:00:00Z",
      last_used_at: "2026-05-18T08:20:00Z",
      expires_at: "2099-05-18T08:00:00Z",
      revoked_at: null,
    },
  ],
  system_status: {
    service: "WealthQuant API",
    version: "0.13.0",
    environment: "development",
    checked_at: "2026-05-18T08:30:00Z",
    database: {
      status: "ok",
      status_text: "正常",
      message: "数据库连接正常。",
    },
    backups: {
      status: "unknown",
      status_text: "待配置",
      message: "尚未接入最近备份状态文件。",
    },
    deployment: {
      status: "ok",
      status_text: "正常",
      message: "生产部署配置已加载。",
    },
  },
};

describe("SettingsCenter", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchSettingsOverview.mockResolvedValue(settingsOverview);
  });

  it("默认展示设置概览并聚合账户安全、交易接入和系统运行状态", async () => {
    renderWithNotifications(<SettingsCenter accessToken="access-token" workspace="overview" />);

    await waitFor(() => {
      expect(apiMocks.fetchSettingsOverview).toHaveBeenCalledWith("access-token");
    });

    expect(screen.getByRole("heading", { name: "设置概览" })).toBeTruthy();
    expect(screen.getByText("设置管理员")).toBeTruthy();
    expect(screen.getByText("A 股现金账户")).toBeTruthy();
    expect(screen.getByText("Paper Sandbox")).toBeTruthy();
    expect(screen.getByText("1 个活跃会话")).toBeTruthy();
    expect(screen.getAllByText("1 个运行事项").length).toBeGreaterThan(0);
  });

  it("交易接入工作区合并展示账本账户、券商连接和交易保护", async () => {
    renderWithNotifications(
      <SettingsCenter accessToken="access-token" workspace="trading-access" />,
    );

    expect(await screen.findByRole("heading", { name: "交易接入" })).toBeTruthy();
    expect(screen.getByText("稳健组合")).toBeTruthy();
    expect(screen.getByText("120000.0000")).toBeTruthy();
    expect(screen.getByText("券商连接")).toBeTruthy();
    expect(screen.getByText("交易保护")).toBeTruthy();
  });

  it("账户安全工作区可以撤销非当前会话并刷新设置快照", async () => {
    apiMocks.fetchSettingsOverview
      .mockResolvedValueOnce({
        ...settingsOverview,
        sessions: [
          ...settingsOverview.sessions,
          {
            ...settingsOverview.sessions[0],
            id: "session-2",
            refresh_token_hint: "efgh5678",
            user_agent: "UnknownBrowser/1.0",
          },
        ],
      })
      .mockResolvedValue(settingsOverview);
    apiMocks.revokeSession.mockResolvedValue(undefined);

    renderWithNotifications(
      <SettingsCenter accessToken="access-token" workspace="account-security" />,
    );

    fireEvent.click(await screen.findByRole("button", { name: "撤销" }));

    await waitFor(() => {
      expect(apiMocks.revokeSession).toHaveBeenCalledWith("access-token", "session-2");
    });
    expect(apiMocks.fetchSettingsOverview).toHaveBeenCalledTimes(2);
  });
});
