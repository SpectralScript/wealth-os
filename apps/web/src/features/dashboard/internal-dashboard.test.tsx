import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchDataOverview: vi.fn(),
  fetchReviewOverview: vi.fn(),
  fetchSettingsOverview: vi.fn(),
  fetchTradingOverview: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);
vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({
    accessToken: "access-token",
    user: {
      display_name: "交易者",
    },
  }),
}));

import { InternalDashboard } from "./internal-dashboard";

const tradingOverview = {
  context: {
    portfolio_id: "portfolio-1",
    account_id: "account-1",
    trade_date: "2026-05-20",
    broker_type: "simulated",
    environment: "sandbox",
  },
  summary: {
    portfolio_count: 1,
    account_count: 1,
    position_count: 1,
    open_order_plan_count: 2,
    pending_risk_count: 1,
    pass_order_plan_count: 0,
    warn_order_plan_count: 1,
    block_order_plan_count: 0,
    submitted_order_count: 1,
    filled_order_count: 0,
    trade_count: 1,
    risk_check_count: 2,
    open_data_quality_issue_count: 0,
    emergency_stop_active: false,
    live_trading_enabled: false,
  },
  portfolios: [],
  accounts: [],
  portfolio_summary: {
    portfolio_id: "portfolio-1",
    cash_balance: "100000.0000",
    available_cash: "88000.0000",
    market_value: "12000.0000",
    total_equity: "112000.0000",
    position_count: 1,
    market_exposure: { CN: "0.10714286" },
    industry_exposure: { 银行: "0.10714286" },
  },
  positions: [
    {
      id: "position-1",
      portfolio_id: "portfolio-1",
      account_id: "account-1",
      market: "CN",
      symbol: "600000.SS",
      quantity: "1000.0000",
      available_quantity: "800.0000",
      average_cost: "10.0000",
      last_price: "12.0000",
      market_value: "12000.0000",
      industry: "银行",
      updated_at: "2026-05-20T09:30:00Z",
      created_at: "2026-05-20T09:30:00Z",
    },
  ],
  order_plans: [],
  orders: [],
  trades: [],
  risk_checks: [],
  risk_summary: { PASS: 1, WARN: 1, BLOCK: 0 },
  broker_status: {
    connections: [{ id: "broker-1", display_name: "Paper Sandbox" }],
    safety_switches: [],
  },
  data_quality_issues: [],
  pending_actions: [],
  timeline: [
    {
      id: "timeline-1",
      item_type: "order_plan",
      title: "计划进入预检查",
      description: "600000.SS 等待风控检查。",
      occurred_at: "2026-05-20T09:45:00Z",
      status: "pending",
      subject_id: "plan-1",
    },
  ],
};

const dataOverview = {
  summary: {
    dataset_count: 4,
    data_dimension_count: 8,
    data_source_count: 2,
    ready_dataset_count: 2,
    degraded_dataset_count: 1,
    failed_dataset_count: 0,
    open_quality_issue_count: 2,
    running_job_count: 1,
  },
  datasets: [
    {
      code: "daily_bar",
      name: "日 K 行情",
      market: "CN",
      category: "market_data",
      status: "degraded",
      status_reason: "数据滞后",
      primary_provider_code: "tushare",
      primary_provider_name: "TuShare",
      fallback_provider_codes: [],
      fallback_provider_names: [],
      latest_job: null,
      latest_success_at: null,
      latest_data_at: null,
      open_quality_issue_count: 2,
      worst_quality_severity: "warning",
      quality_issue_types: ["STALE_DATA"],
    },
  ],
  dimensions: [],
};

const settingsOverview = {
  user: {
    id: "user-1",
    email: "trader@example.com",
    display_name: "交易者",
    is_active: true,
    role_names: ["trader"],
    created_at: "2026-05-20T08:00:00Z",
    updated_at: "2026-05-20T08:00:00Z",
  },
  summary: {
    active_account_count: 1,
    broker_connection_count: 1,
    active_session_count: 1,
    system_issue_count: 1,
    emergency_stop_active: false,
    live_trading_enabled: false,
  },
  accounts: [],
  broker_status: {
    connections: [{ id: "broker-1", display_name: "Paper Sandbox" }],
    safety_switches: [],
  },
  sessions: [],
  system_status: {
    service: "WealthQuant API",
    version: "0.1.0",
    environment: "test",
    checked_at: "2026-05-20T08:00:00Z",
    database: { status: "OK", message: "正常" },
    backups: { status: "DEGRADED", message: "需要确认备份" },
    deployment: { status: "OK", message: "正常" },
  },
};

const reviewOverview = {
  portfolio_id: "portfolio-1",
  start: "2026-05-01",
  end: "2026-05-31",
  daily_review_count: 3,
  trade_review_count: 2,
  mistake_count: 1,
  open_action_item_count: 1,
  latest_performance_date: "2026-05-20",
  latest_return_rate: "0.01000000",
  total_return_rate: "0.02000000",
  total_realized_pnl: "2000.0000",
  total_unrealized_pnl: "300.0000",
  total_fee: "8.0000",
  net_pnl: "2292.0000",
};

describe("今日总览", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchTradingOverview.mockResolvedValue(tradingOverview);
    apiMocks.fetchDataOverview.mockResolvedValue(dataOverview);
    apiMocks.fetchSettingsOverview.mockResolvedValue(settingsOverview);
    apiMocks.fetchReviewOverview.mockResolvedValue(reviewOverview);
  });

  it("汇总交易、数据、设置和复盘形成可操作仪表盘", async () => {
    render(<InternalDashboard />);

    await waitFor(() => {
      expect(apiMocks.fetchTradingOverview).toHaveBeenCalledWith("access-token");
    });

    expect(apiMocks.fetchReviewOverview).toHaveBeenCalledWith(
      "access-token",
      expect.objectContaining({ portfolioId: "portfolio-1" }),
    );
    expect(screen.getByRole("heading", { name: "今日总览" })).toBeTruthy();
    expect(screen.getByText("先处理待办")).toBeTruthy();
    expect(screen.getByText("112,000")).toBeTruthy();
    expect(screen.getByText("有交易计划等待预检查")).toBeTruthy();
    expect(screen.getByText("数据质量存在待处理事项")).toBeTruthy();
    expect(screen.getByText("系统运行事项需要确认")).toBeTruthy();
    expect(screen.getByText("复盘改进动作尚未闭环")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "今日流程" })).toBeTruthy();
    expect(screen.getByRole("link", { name: /确认数据/ }).getAttribute("href")).toBe(
      "/data/items",
    );
    expect(
      screen.getByRole("link", { name: /数据质量存在待处理事项/ }).getAttribute("href"),
    ).toBe("/data/items");
    expect(screen.getByRole("heading", { name: "主要持仓" })).toBeTruthy();
    expect(screen.getByText("CN / 600000.SS")).toBeTruthy();
    expect(screen.getByText("计划进入预检查")).toBeTruthy();
  });

  it("刷新按钮会重新拉取总览数据", async () => {
    render(<InternalDashboard />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "刷新数据" })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "刷新数据" }));

    await waitFor(() => {
      expect(apiMocks.fetchTradingOverview).toHaveBeenCalledTimes(2);
    });
  });

  it("局部接口失败时保留可用信息并展示错误说明", async () => {
    apiMocks.fetchDataOverview.mockRejectedValue(new Error("数据服务不可用"));

    render(<InternalDashboard />);

    await waitFor(() => {
      expect(screen.getByText(/数据概览加载失败：数据服务不可用/)).toBeTruthy();
    });

    expect(screen.getByRole("heading", { name: "风控与交易状态" })).toBeTruthy();
    expect(screen.getByText("安全门")).toBeTruthy();
    expect(screen.getByText("有交易计划等待预检查")).toBeTruthy();
  });
});
