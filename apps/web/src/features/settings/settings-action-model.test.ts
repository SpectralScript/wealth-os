import { describe, expect, it } from "vitest";

import type { SettingsOverviewRead } from "@/types/settings";

import { buildSettingsActionItems } from "./settings-action-model";

const overview = {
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
    active_session_count: 1,
    system_issue_count: 0,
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
      status: "ok",
      status_text: "正常",
      message: "备份状态正常。",
    },
    deployment: {
      status: "ok",
      status_text: "正常",
      message: "生产部署配置已加载。",
    },
    strategy_health_alerting: {
      status: "ok",
      status_text: "已就绪",
      message: "签名 webhook 已配置。",
    },
    quant_runtime: {
      status: "ok",
      status_text: "正常",
      message: "WealthQuant 公共 API 兼容。",
    },
  },
} satisfies SettingsOverviewRead;

describe("settings action model", () => {
  it("把系统风险映射为设置处理动作", () => {
    expect(
      buildSettingsActionItems({
        ...overview,
        summary: {
          ...overview.summary,
          system_issue_count: 2,
        },
      }),
    ).toEqual([
      {
        title: "系统运行事项需要确认",
        description:
          "2 个运行组件存在待处理状态，先检查数据保存、备份保护、服务可用性和策略健康告警。",
        href: "/settings/system",
        label: "系统运行",
        actionLabel: "去检查系统运行",
        tone: "degraded",
      },
    ]);
  });

  it("在缺少账本账户时提示先核对账户边界", () => {
    expect(
      buildSettingsActionItems({
        ...overview,
        accounts: [],
        summary: {
          ...overview.summary,
          active_account_count: 0,
        },
      }),
    ).toEqual([
      {
        title: "尚未建立账本账户",
        description: "缺少可用于决策前核对现金、持仓和账户边界的账本账户，先补齐账户与持仓证据。",
        href: "/portfolio/accounts",
        label: "账本账户",
        actionLabel: "去核对账户边界",
        tone: "neutral",
      },
    ]);
  });

  it("在账户和系统运行都正常时不产生动作", () => {
    expect(buildSettingsActionItems(overview)).toEqual([]);
  });
});
