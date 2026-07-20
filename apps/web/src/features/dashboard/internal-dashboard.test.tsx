import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type {
  DashboardProjectionRead,
  DashboardTradingSummaryRead,
} from "@/types/dashboard";

const dashboardApiMocks = vi.hoisted(() => ({
  fetchDashboardOverview: vi.fn(),
}));
const legacyApiMocks = vi.hoisted(() => ({
  createPortfolioSetup: vi.fn(),
}));

vi.mock("@/lib/api/dashboard", () => dashboardApiMocks);
vi.mock("@/lib/api-client", () => legacyApiMocks);
vi.mock("@/components/ui/notification", () => ({
  useNotifications: () => ({ notify: vi.fn() }),
}));
vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({
    accessToken: "access-token",
    user: { display_name: "交易者" },
  }),
}));

import { InternalDashboard } from "./internal-dashboard";

const trading = {
  summary: {
    portfolio_count: 1,
    account_count: 1,
    position_count: 1,
    open_order_plan_count: 2,
    pending_risk_count: 1,
    pass_order_plan_count: 0,
    warn_order_plan_count: 1,
    block_order_plan_count: 0,
    submitted_order_count: 0,
    filled_order_count: 0,
    trade_count: 1,
    risk_check_count: 2,
    open_data_quality_issue_count: 2,
    emergency_stop_active: false,
    live_trading_enabled: false,
  },
  portfolio_summary: {
    portfolio_id: "portfolio-1",
    base_currency: "CNY",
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
      instrument_id: null,
      market: "CN",
      symbol: "600000.SS",
      quantity: "1000.0000",
      available_quantity: "800.0000",
      average_cost: "10.0000",
      last_price: "12.0000",
      market_value: "12000.0000",
      industry: "银行",
      updated_at: "2026-07-20T09:30:00Z",
      created_at: "2026-07-20T09:30:00Z",
    },
  ],
  risk_summary: { PASS: 1, WARN: 1, BLOCK: 0 },
  timeline: [
    {
      id: "timeline-1",
      item_type: "order_plan",
      title: "计划进入预检查",
      description: "600000.SS 等待风控检查。",
      occurred_at: "2026-07-20T09:45:00Z",
      status: "pending",
      subject_id: "plan-1",
    },
  ],
} satisfies DashboardTradingSummaryRead;

function buildProjection(
  overrides: Partial<DashboardProjectionRead> = {},
): DashboardProjectionRead {
  return {
    as_of: "2026-07-20T10:00:00Z",
    trading,
    data: {
      data_item_count: 8,
      configured_item_count: 6,
      ready_dataset_count: 2,
      degraded_dataset_count: 1,
      failed_dataset_count: 0,
      open_quality_issue_count: 2,
      running_job_count: 1,
      action_href: "/data/items",
      datasets: [
        {
          code: "daily_bar",
          name: "日 K 行情",
          status: "degraded",
          status_reason: "数据滞后",
          latest_data_at: "2026-07-19T15:00:00Z",
          open_quality_issue_count: 2,
        },
      ],
    },
    research: {
      market_count: 2,
      instrument_count: 20,
      watchlist_item_count: 6,
      strategy_count: 2,
      backtest_count: 3,
      active_signal_count: 4,
      signal_action_href: "/research/signal-desk",
    },
    settings: {
      broker_connection_count: 1,
      emergency_stop_active: false,
      live_trading_enabled: false,
      system_issue_count: 0,
    },
    review: {
      portfolio_id: "portfolio-1",
      total_return_rate: "0.0312",
      open_action_item_count: 1,
      daily_review_count: 1,
      trade_count: 1,
      trade_review_count: 0,
    },
    verdict: {
      tone: "degraded",
      label: "需要先处理风险",
      description: "先完成风险预检查，再推进订单执行。",
    },
    priority_items: [
      {
        title: "有交易计划等待预检查",
        description: "1 个计划尚未完成风险预检查。",
        href: "/trading/risk",
        tone: "degraded",
        label: "风控",
        action_label: "执行风险预检查",
      },
    ],
    workflow: {
      completed_count: 1,
      total_count: 2,
      current_step: {
        key: "risk",
        title: "生成计划并通过风控",
        description: "先核验数据质量、资金、持仓和限制条件。",
        evidence: "1 个计划等待预检查。",
        href: "/trading/risk",
        icon_key: "risk",
        status: "action",
        status_label: "等待预检查",
        action_label: "执行风险预检查",
        action_type: "link",
        is_current: true,
      },
      steps: [
        {
          key: "data",
          title: "建立可信数据基础",
          description: "核心数据可用。",
          evidence: "2 个数据集可用。",
          href: "/data/items",
          icon_key: "data",
          status: "completed",
          status_label: "数据可信",
          action_label: "查看数据状态",
          action_type: "link",
          is_current: false,
        },
        {
          key: "risk",
          title: "生成计划并通过风控",
          description: "先核验数据质量、资金、持仓和限制条件。",
          evidence: "1 个计划等待预检查。",
          href: "/trading/risk",
          icon_key: "risk",
          status: "action",
          status_label: "等待预检查",
          action_label: "执行风险预检查",
          action_type: "link",
          is_current: true,
        },
      ],
    },
    findings: ["数据质量存在 2 个待处理事项"],
    ...overrides,
  };
}

describe("InternalDashboard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    dashboardApiMocks.fetchDashboardOverview.mockResolvedValue(buildProjection());
  });

  it("只读取一次服务端首页投影并展示权威工作流", async () => {
    render(<InternalDashboard />);

    expect(await screen.findByRole("heading", { name: "今日总览" })).toBeTruthy();
    expect(dashboardApiMocks.fetchDashboardOverview).toHaveBeenCalledTimes(1);
    expect(dashboardApiMocks.fetchDashboardOverview).toHaveBeenCalledWith("access-token");
    expect(screen.getByText("112,000")).toBeTruthy();
    expect(screen.getByText("当前任务 · 等待预检查")).toBeTruthy();
    expect(screen.getByText("生成计划并通过风控")).toBeTruthy();
    expect(screen.getByText("2. 生成计划并通过风控")).toBeTruthy();
    expect(screen.getByText("有交易计划等待预检查")).toBeTruthy();
    expect(screen.getByText("数据质量存在 2 个待处理事项")).toBeTruthy();
  });

  it("刷新时重新读取同一个首页投影", async () => {
    render(<InternalDashboard />);
    await screen.findByRole("heading", { name: "今日总览" });

    fireEvent.click(screen.getByRole("button", { name: "刷新数据" }));

    await waitFor(() => {
      expect(dashboardApiMocks.fetchDashboardOverview).toHaveBeenCalledTimes(2);
    });
  });

  it("首页投影失败时提供同端点重试路径", async () => {
    dashboardApiMocks.fetchDashboardOverview
      .mockRejectedValueOnce(new Error("投影服务暂不可用"))
      .mockResolvedValueOnce(buildProjection());

    render(<InternalDashboard />);

    expect(await screen.findByText("投影服务暂不可用")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "重新加载" }));

    expect(await screen.findByRole("heading", { name: "今日总览" })).toBeTruthy();
    expect(dashboardApiMocks.fetchDashboardOverview).toHaveBeenCalledTimes(2);
  });
});
