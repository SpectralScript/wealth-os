import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  createPortfolioSetup: vi.fn(),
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
    apiMocks.createPortfolioSetup.mockResolvedValue({
      account: { id: "account-new", name: "模拟现金账户" },
      portfolio: { id: "portfolio-new", name: "我的投资组合" },
    });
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
    expect(screen.getByText("已连接 · 模拟券商 · 沙箱")).toBeTruthy();
    expect(screen.queryByText("已连接 · paper · sandbox")).toBeNull();
    expect(screen.getByText("1 个活跃会话")).toBeTruthy();
    expect(screen.getAllByText("1 个运行事项").length).toBeGreaterThan(0);
  });

  it("设置概览展示安全动作并指向对应处理入口", async () => {
    renderWithNotifications(<SettingsCenter accessToken="access-token" workspace="overview" />);

    expect(await screen.findByRole("heading", { name: "安全动作" })).toBeTruthy();
    const action = screen.getByText("系统运行事项需要确认").closest("a");

    expect(action?.getAttribute("href")).toBe("/settings/system");
    expect(
      screen.getByText("1 个运行组件存在待处理状态，先检查数据保存、备份保护和服务可用性。"),
    ).toBeTruthy();
  });

  it("设置概览缺少账本账户时提示先核对账户边界", async () => {
    apiMocks.fetchSettingsOverview.mockResolvedValue({
      ...settingsOverview,
      accounts: [],
      summary: {
        ...settingsOverview.summary,
        active_account_count: 0,
        system_issue_count: 0,
      },
    });

    renderWithNotifications(<SettingsCenter accessToken="access-token" workspace="overview" />);

    expect(await screen.findByRole("heading", { name: "安全动作" })).toBeTruthy();
    const action = screen.getByRole("link", { name: /尚未建立账本账户/ });

    expect(action.getAttribute("href")).toBe("/settings/trading-access");
    expect(
      screen.getByText("缺少可用于下单前核对现金、持仓和账户边界的账本账户，先补齐账户与持仓证据。"),
    ).toBeTruthy();
  });

  it("系统设置页面用中文展示运行环境", async () => {
    renderWithNotifications(<SettingsCenter accessToken="access-token" workspace="system" />);

    expect(await screen.findByRole("heading", { name: "系统运行" })).toBeTruthy();
    expect(screen.getByText("开发环境")).toBeTruthy();
    expect(screen.queryByText("development")).toBeNull();
  });

  it("交易接入页面合并展示账本账户、券商连接和交易保护", async () => {
    apiMocks.fetchSettingsOverview.mockResolvedValue({
      ...settingsOverview,
      broker_status: {
        ...settingsOverview.broker_status,
        safety_switches: [
          {
            id: "switch-1",
            portfolio_id: "portfolio-1",
            scope_type: "portfolio",
            scope_id: "portfolio-1",
            broker_type: "*",
            environment: "*",
            switch_code: "emergency_stop",
            is_active: true,
            reason: "测试组合紧急停止。",
            activated_at: "2026-05-18T08:35:00Z",
            deactivated_at: null,
            created_at: "2026-05-18T08:35:00Z",
            updated_at: "2026-05-18T08:35:00Z",
          },
        ],
      },
    });

    renderWithNotifications(
      <SettingsCenter accessToken="access-token" workspace="trading-access" />,
    );

    expect(await screen.findByRole("heading", { name: "交易接入" })).toBeTruthy();
    await waitFor(() => {
      expect(screen.getByText("稳健组合")).toBeTruthy();
    });
    expect(screen.getByText("120,000.00")).toBeTruthy();
    expect(screen.getByText("80,000.00")).toBeTruthy();
    expect(screen.queryByText("120000.0000")).toBeNull();
    expect(screen.queryByText("80000.0000")).toBeNull();
    expect(screen.getByText("券商连接")).toBeTruthy();
    expect(screen.getByText("模拟券商 · 沙箱")).toBeTruthy();
    expect(screen.getByText("交易保护")).toBeTruthy();
    expect(screen.getByText("组合 · 紧急停止")).toBeTruthy();
    expect(screen.getByText("全部券商 · 全部环境")).toBeTruthy();
    expect(screen.queryByText("paper · 沙箱")).toBeNull();
    expect(screen.queryByText("* · *")).toBeNull();
  });

  it("交易接入页面没有记录时提供配置和交易回路入口", async () => {
    apiMocks.fetchSettingsOverview.mockResolvedValue({
      ...settingsOverview,
      accounts: [],
      broker_status: {
        ...settingsOverview.broker_status,
        connections: [],
        safety_switches: [],
      },
      summary: {
        ...settingsOverview.summary,
        active_account_count: 0,
        broker_connection_count: 0,
      },
    });

    renderWithNotifications(
      <SettingsCenter accessToken="access-token" workspace="trading-access" />,
    );

    expect(await screen.findByRole("heading", { name: "暂无账本账户" })).toBeTruthy();
    const emptyAccountState = screen
      .getByRole("heading", { name: "暂无账本账户" })
      .closest('[data-slot="empty"]');
    expect(emptyAccountState).toBeTruthy();
    expect(
      within(emptyAccountState as HTMLElement).getByText(
        "暂无账本账户。先创建模拟组合和现金账户，再进入持仓、计划、风控与复盘闭环。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyAccountState as HTMLElement).getByRole("button", { name: "创建模拟账本" }),
    ).toBeTruthy();
    expect(
      within(emptyAccountState as HTMLElement)
        .getByRole("link", { name: "查看账户与持仓" })
        .getAttribute("href"),
    ).toBe("/trading/positions");
    expect(
      within(emptyAccountState as HTMLElement)
        .getByRole("link", { name: "查看交易计划" })
        .getAttribute("href"),
    ).toBe("/trading/plans");

    expect(screen.getByRole("heading", { name: "暂无券商连接" })).toBeTruthy();
    const emptyBrokerState = screen
      .getByRole("heading", { name: "暂无券商连接" })
      .closest('[data-slot="empty"]');
    expect(emptyBrokerState).toBeTruthy();
    expect(
      within(emptyBrokerState as HTMLElement).getByText(
        "暂无券商连接。先确认执行连接，再用风控与安全检查是否允许提交订单。",
      ),
    ).toBeTruthy();
    const brokerActions = within(emptyBrokerState as HTMLElement).getByRole("group", {
      name: "券商连接恢复路径",
    });
    expect(
      within(brokerActions)
        .getByRole("link", { name: "查看订单执行" })
        .getAttribute("href"),
    ).toBe("/trading/execution");
    expect(
      within(brokerActions)
        .getByRole("link", { name: "检查风控与安全" })
        .getAttribute("href"),
    ).toBe("/trading/risk");

    expect(screen.getByRole("heading", { name: "暂无交易保护记录" })).toBeTruthy();
    const emptyProtectionState = screen
      .getByRole("heading", { name: "暂无交易保护记录" })
      .closest('[data-slot="empty"]');
    expect(emptyProtectionState).toBeTruthy();
    expect(
      within(emptyProtectionState as HTMLElement).getByText(
        "暂无交易保护记录。实盘前应确认安全开关和订单执行路径，避免缺少阻断证据。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyProtectionState as HTMLElement)
        .getByRole("link", { name: "查看风控与安全" })
        .getAttribute("href"),
    ).toBe("/trading/risk");
    expect(
      within(emptyProtectionState as HTMLElement)
        .getByRole("link", { name: "查看订单执行" })
        .getAttribute("href"),
    ).toBe("/trading/execution");
    expect(screen.queryByText("暂无数据")).toBeNull();
  });

  it("账户安全页面可以撤销非当前会话并刷新设置快照", async () => {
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

  it("账户安全页面用统一证据列表展示会话设备和有效期", async () => {
    renderWithNotifications(
      <SettingsCenter accessToken="access-token" workspace="account-security" />,
    );

    expect(await screen.findByRole("heading", { name: "登录会话" })).toBeTruthy();

    const sessionFacts = screen.getByText("设备").closest("dl");
    expect(sessionFacts?.className).toContain("xl:grid-cols-5");
    expect(screen.getByText("过期时间").closest("dl")).toBe(sessionFacts);
  });

  it("账户安全页面没有登录会话时提供重新检查和安全入口", async () => {
    apiMocks.fetchSettingsOverview.mockResolvedValue({
      ...settingsOverview,
      sessions: [],
      summary: {
        ...settingsOverview.summary,
        active_session_count: 0,
      },
    });

    renderWithNotifications(
      <SettingsCenter accessToken="access-token" workspace="account-security" />,
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无登录会话" })).toBeTruthy();
    });

    const emptySessionState = screen
      .getByRole("heading", { name: "暂无登录会话" })
      .closest('[data-slot="empty"]');
    expect(emptySessionState).toBeTruthy();
    expect(within(emptySessionState as HTMLElement).getByText("当前账号暂无登录会话。")).toBeTruthy();
    expect(
      within(emptySessionState as HTMLElement)
        .getByRole("link", { name: "查看账户安全" })
        .getAttribute("href"),
    ).toBe("/settings/account-security");

    fireEvent.click(
      within(emptySessionState as HTMLElement).getByRole("button", { name: "重新检查会话" }),
    );

    await waitFor(() => {
      expect(apiMocks.fetchSettingsOverview).toHaveBeenCalledTimes(2);
    });
    expect(screen.queryByText("暂无数据")).toBeNull();
  });
});
