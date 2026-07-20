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
    broker_connection_count: 1,
    active_session_count: 1,
    system_issue_count: 0,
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
  },
} satisfies SettingsOverviewRead;

describe("settings action model", () => {
  it("把交易安全和系统风险映射为设置处理动作", () => {
    expect(
      buildSettingsActionItems({
        ...overview,
        summary: {
          ...overview.summary,
          emergency_stop_active: true,
          live_trading_enabled: true,
          system_issue_count: 2,
        },
        broker_status: {
          ...overview.broker_status,
          emergency_stop_active: true,
          live_trading_enabled: true,
        },
      }),
    ).toEqual([
      {
        title: "交易安全门已启用",
        description: "紧急停止正在阻断下单路径，先确认触发原因、影响范围和恢复条件。",
        href: "/settings/trading-access",
        label: "安全门",
        actionLabel: "去处理安全门",
        tone: "failed",
      },
      {
        title: "实盘权限已开启",
        description: "确认券商连接、交易保护和账户边界，避免在未核验状态下提交真实委托。",
        href: "/settings/trading-access",
        label: "实盘权限",
        actionLabel: "去核验实盘权限",
        tone: "degraded",
      },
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

  it("在缺少交易接入时提示补齐券商连接", () => {
    expect(
      buildSettingsActionItems({
        ...overview,
        summary: {
          ...overview.summary,
          broker_connection_count: 0,
        },
        broker_status: {
          ...overview.broker_status,
          connections: [],
        },
      }),
    ).toEqual([
      {
        title: "尚未配置交易连接",
        description: "先建立模拟或实盘券商连接，再把研究信号、风控检查和交易执行串起来。",
        href: "/settings/trading-access",
        label: "交易接入",
        actionLabel: "去配置交易连接",
        tone: "neutral",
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
        description: "缺少可用于下单前核对现金、持仓和账户边界的账本账户，先补齐账户与持仓证据。",
        href: "/settings/trading-access",
        label: "账本账户",
        actionLabel: "去核对账户边界",
        tone: "neutral",
      },
    ]);
  });

  it("在安全、交易接入和系统运行都正常时不产生动作", () => {
    expect(buildSettingsActionItems(overview)).toEqual([]);
  });
});
