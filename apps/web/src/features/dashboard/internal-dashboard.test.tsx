import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { DataDimensionItemRead } from "@/types/datahub";

const apiMocks = vi.hoisted(() => ({
  createPortfolioSetup: vi.fn(),
  fetchBacktests: vi.fn(),
  fetchDataOverview: vi.fn(),
  fetchInstruments: vi.fn(),
  fetchMarkets: vi.fn(),
  fetchReviewOverview: vi.fn(),
  fetchSettingsOverview: vi.fn(),
  fetchSignals: vi.fn(),
  fetchStrategies: vi.fn(),
  fetchTradingOverview: vi.fn(),
  fetchWatchlists: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);
vi.mock("@/components/ui/notification", () => ({
  useNotifications: () => ({ notify: vi.fn() }),
}));
vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({
    accessToken: "access-token",
    user: {
      display_name: "交易者",
    },
  }),
}));

import { InternalDashboard } from "./internal-dashboard";

function dataDimensionItem(item: Partial<DataDimensionItemRead>): DataDimensionItemRead {
  return {
    cadence: "quarterly",
    can_sync: true,
    code: "financial_indicator",
    dataset_codes: ["financial_indicator"],
    dataset_names: ["财务指标"],
    description: "财务指标",
    fallback_provider_codes: [],
    fallback_provider_names: [],
    importance: "core",
    latest_job: null,
    latest_updated_at: null,
    name: "财务指标",
    open_quality_issue_count: 2,
    primary_key: ["symbol", "period"],
    primary_provider_code: "tushare",
    primary_provider_name: "Tushare",
    provider_mappings: [],
    quality_summary: {
      affected_datasets: ["financial_indicator"],
      affected_symbols: ["600000.SS"],
      blocking: true,
      issue_types: ["missing_value"],
      latest_issue_at: "2026-05-15T15:00:00Z",
      open_issue_count: 2,
      suggested_action: "sync",
      worst_severity: "high",
    },
    recommended_action: "sync",
    recommended_action_label: "补跑同步",
    recommended_action_reason: "先补齐财务指标缺口，再确认研究信号。",
    schema_fields: [],
    schema_version: "v1",
    source_health_summary: "主源可用",
    sources: [],
    status: "degraded",
    status_reason: "存在待处理质量问题。",
    sync_disabled_reason: null,
    time_field: "period",
    update_frequency: "季频",
    update_trigger: "manual_or_schedule",
    ...item,
  };
}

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
    submitted_order_count: 0,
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
  trade_count: 2,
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

const activeSignal = {
  id: "signal-1",
  strategy_version_id: "version-1",
  strategy_run_id: "run-1",
  strategy_code: "simple_momentum",
  strategy_version: "v1",
  market: "CN",
  symbol: "600000.SS",
  signal_date: "2026-05-20",
  signal_type: "strategy_signal",
  direction: "buy",
  confidence: "0.7200",
  status: "active",
  reason: "突破近 20 日高点。",
  expires_at: null,
  details: {},
  created_at: "2026-05-20T09:30:00Z",
};

describe("今日总览", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchTradingOverview.mockResolvedValue(tradingOverview);
    apiMocks.fetchDataOverview.mockResolvedValue(dataOverview);
    apiMocks.fetchSettingsOverview.mockResolvedValue(settingsOverview);
    apiMocks.fetchReviewOverview.mockResolvedValue(reviewOverview);
    apiMocks.fetchSignals.mockResolvedValue([]);
    apiMocks.fetchMarkets.mockResolvedValue([{ code: "CN" }]);
    apiMocks.fetchInstruments.mockResolvedValue({
      has_next: false,
      items: [{}],
      limit: 1,
      offset: 0,
      total: 1,
    });
    apiMocks.fetchWatchlists.mockResolvedValue([{ id: "watchlist-1", items: [{ id: "item-1" }] }]);
    apiMocks.fetchStrategies.mockResolvedValue([{ id: "strategy-1" }]);
    apiMocks.fetchBacktests.mockResolvedValue([{ id: "backtest-1" }]);
    apiMocks.createPortfolioSetup.mockResolvedValue({
      account: { id: "account-new", name: "模拟现金账户" },
      portfolio: { id: "portfolio-new", name: "我的投资组合" },
    });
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
    expect(apiMocks.fetchSignals).toHaveBeenCalledWith("access-token", {
      status: "active",
      limit: 5,
    });
    expect(screen.getByRole("heading", { name: "今日总览" })).toBeTruthy();
    const introActions = screen.getByRole("group", { name: "今日快捷入口" });
    expect(within(introActions).getByRole("link", { name: "查看交易计划" }).getAttribute("href")).toBe(
      "/trading/plans",
    );
    expect(within(introActions).getByRole("link", { name: "同步数据" }).getAttribute("href")).toBe(
      "/data/runs",
    );
    expect(screen.getByText("先处理待办")).toBeTruthy();
    expect(screen.getByText("112,000")).toBeTruthy();
    expect(screen.getByRole("link", { name: "去查看账户与持仓" }).getAttribute("href")).toBe(
      "/trading/positions",
    );
    expect(screen.getByRole("link", { name: "去处理交易计划" }).getAttribute("href")).toBe(
      "/trading/plans",
    );
    expect(screen.getByRole("link", { name: "去核验数据事项" }).getAttribute("href")).toBe(
      "/data/items",
    );
    expect(screen.getByText("研究信号")).toBeTruthy();
    expect(screen.getByText("0 条待确认")).toBeTruthy();
    expect(screen.getByRole("link", { name: "去确认研究信号" }).getAttribute("href")).toBe(
      "/research/signal-desk",
    );
    expect(screen.getByRole("link", { name: "去完成本期复盘" }).getAttribute("href")).toBe(
      "/reviews/journal",
    );
    expect(screen.getByText("有交易计划等待预检查")).toBeTruthy();
    expect(screen.getByText("数据质量存在待处理事项")).toBeTruthy();
    expect(screen.getByText("系统运行事项需要确认")).toBeTruthy();
    expect(screen.getByText("复盘改进动作尚未闭环")).toBeTruthy();
    expect(screen.getByText("按安全、数据、研究、风控和复盘顺序聚合今天最该先处理的事项。")).toBeTruthy();
    expect(screen.getByRole("link", { name: /本期复盘/ }).getAttribute("href")).toBe(
      "/reviews/journal",
    );
    expect(screen.getByRole("heading", { name: "投资决策闭环" })).toBeTruthy();
    expect(screen.getAllByText("2 个数据质量问题阻止新计划推进。").length).toBeGreaterThan(0);
    expect(screen.getAllByRole("link", { name: /先修复数据/ })[0]?.getAttribute("href")).toBe(
      "/data/items",
    );
    expect(
      screen.getByRole("link", { name: /数据质量存在待处理事项/ }).getAttribute("href"),
    ).toBe("/data/items");
    expect(screen.getByRole("heading", { name: "主要持仓" })).toBeTruthy();
    expect(screen.getByText("CN / 600000.SS")).toBeTruthy();
    expect(screen.getByText("日 K 行情")).toBeTruthy();
    expect(screen.getByText("最新数据：暂无时间")).toBeTruthy();
    expect(screen.getByText("质量问题：2 个")).toBeTruthy();
    expect(screen.getByText("数据滞后")).toBeTruthy();
    expect(screen.getByRole("link", { name: "处理数据问题" }).getAttribute("href")).toBe(
      "/data/items",
    );
    expect(screen.queryByText("日 K 行情 · degraded")).toBeNull();
    expect(screen.queryByText("日 K 行情 · 降级")).toBeNull();
    expect(screen.getByText("计划进入预检查")).toBeTruthy();
    expect(screen.getByText("待处理")).toBeTruthy();
    expect(screen.queryByText("pending")).toBeNull();
    expect(screen.getByRole("link", { name: /进入复盘/ }).getAttribute("href")).toBe(
      "/reviews/journal",
    );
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

  it("数据事项指标直达最紧急的数据质量修复入口", async () => {
    apiMocks.fetchDataOverview.mockResolvedValue({
      ...dataOverview,
      dimensions: [
        {
          code: "fundamental",
          description: "财务与基本面数据",
          items: [dataDimensionItem({ code: "financial_indicator" })],
          name: "基本面",
        },
      ],
    });

    render(<InternalDashboard />);

    await waitFor(() => {
      expect(screen.getByRole("link", { name: "去核验数据事项" })).toBeTruthy();
    });

    expect(screen.getByRole("link", { name: "去核验数据事项" }).getAttribute("href")).toBe(
      "/data/items/financial_indicator",
    );
    expect(screen.getAllByRole("link", { name: /先修复数据/ })[0]?.getAttribute("href")).toBe(
      "/data/items/financial_indicator",
    );
    expect(screen.getByRole("link", { name: "处理数据问题" }).getAttribute("href")).toBe(
      "/data/items/financial_indicator",
    );
  });

  it("实盘权限开启时在今日优先队列提示先确认交易接入", async () => {
    apiMocks.fetchSettingsOverview.mockResolvedValue({
      ...settingsOverview,
      summary: {
        ...settingsOverview.summary,
        live_trading_enabled: true,
      },
    });

    render(<InternalDashboard />);

    await waitFor(() => {
      expect(screen.getByText("实盘权限已开启")).toBeTruthy();
    });

    expect(screen.getByRole("link", { name: /实盘权限已开启/ }).getAttribute("href")).toBe(
      "/settings/trading-access",
    );
    expect(screen.getAllByText("实盘权限").length).toBeGreaterThan(0);
  });

  it("缺少账本账户时在今日优先队列提示先核对账户边界", async () => {
    apiMocks.fetchSettingsOverview.mockResolvedValue({
      ...settingsOverview,
      summary: {
        ...settingsOverview.summary,
        active_account_count: 0,
        system_issue_count: 0,
      },
    });
    apiMocks.fetchTradingOverview.mockResolvedValue({
      ...tradingOverview,
      context: {
        ...tradingOverview.context,
        account_id: null,
      },
      summary: {
        ...tradingOverview.summary,
        account_count: 0,
        pending_risk_count: 0,
        warn_order_plan_count: 0,
      },
      accounts: [],
      portfolio_summary: null,
      positions: [],
    });
    apiMocks.fetchDataOverview.mockResolvedValue({
      ...dataOverview,
      summary: {
        ...dataOverview.summary,
        open_quality_issue_count: 0,
      },
    });
    apiMocks.fetchReviewOverview.mockResolvedValue({
      ...reviewOverview,
      open_action_item_count: 0,
    });

    render(<InternalDashboard />);

    await waitFor(() => {
      expect(screen.getByText("尚未建立账本账户")).toBeTruthy();
    });

    expect(screen.getByText("缺少可用于下单前核对现金、持仓和账户边界的账本账户，先补齐账户与持仓证据。")).toBeTruthy();
    expect(screen.getByRole("link", { name: /尚未建立账本账户/ }).getAttribute("href")).toBe(
      "/dashboard#investment-workflow",
    );
    expect(screen.getAllByRole("button", { name: /创建模拟账本/ }).length).toBeGreaterThan(0);

    fireEvent.click(screen.getAllByRole("button", { name: "创建模拟账本" })[0] as HTMLElement);
    expect(screen.getByRole("heading", { name: "建立模拟投资账本" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "确认建立模拟账本" }));

    await waitFor(() => {
      expect(apiMocks.createPortfolioSetup).toHaveBeenCalledWith("access-token", {
        account_name: "模拟现金账户",
        base_currency: "CNY",
        description: "用于研究、模拟交易和复盘的默认组合。",
        initial_cash: "100000",
        name: "我的投资组合",
      });
    });
  });

  it("紧急停止启用时今日流程先处理交易安全门", async () => {
    apiMocks.fetchSettingsOverview.mockResolvedValue({
      ...settingsOverview,
      summary: {
        ...settingsOverview.summary,
        emergency_stop_active: true,
      },
    });

    render(<InternalDashboard />);

    await waitFor(() => {
      expect(screen.getAllByRole("link", { name: /处理交易安全门/ }).length).toBeGreaterThan(0);
    });

    expect(screen.getAllByRole("link", { name: /处理交易安全门/ })[0]?.getAttribute("href")).toBe(
      "/settings/trading-access",
    );
    expect(screen.getAllByText("交易安全门处于阻断状态。").length).toBeGreaterThan(0);
  });

  it("没有持仓和交易事件时提供可执行的下一步入口", async () => {
    apiMocks.fetchTradingOverview.mockResolvedValue({
      ...tradingOverview,
      summary: {
        ...tradingOverview.summary,
        position_count: 0,
        trade_count: 0,
      },
      positions: [],
      timeline: [],
    });

    render(<InternalDashboard />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无主要持仓" })).toBeTruthy();
    });

    const emptyPositionState = screen
      .getByRole("heading", { name: "暂无主要持仓" })
      .closest('[data-slot="empty"]');
    expect(emptyPositionState).toBeTruthy();
    expect(
      within(emptyPositionState as HTMLElement).getByText(
        "暂无主要持仓。先同步账户与持仓，再确认今天是否需要调整交易计划。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyPositionState as HTMLElement)
        .getByRole("link", { name: "同步持仓数据" })
        .getAttribute("href"),
    ).toBe("/data/runs");
    expect(
      within(emptyPositionState as HTMLElement)
        .getByRole("link", { name: "查看账户与持仓" })
        .getAttribute("href"),
    ).toBe(
      "/trading/positions",
    );

    expect(screen.getByRole("heading", { name: "暂无交易事件记录" })).toBeTruthy();
    const emptyTimelineState = screen
      .getByRole("heading", { name: "暂无交易事件记录" })
      .closest('[data-slot="empty"]');
    expect(emptyTimelineState).toBeTruthy();
    expect(
      within(emptyTimelineState as HTMLElement).getByText(
        "暂无交易事件记录。先创建或检查交易计划，执行后再回到成交记录和复盘闭环。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyTimelineState as HTMLElement)
        .getByRole("link", { name: "创建交易计划" })
        .getAttribute("href"),
    ).toBe("/trading/plans");
    expect(
      within(emptyTimelineState as HTMLElement)
        .getByRole("link", { name: "查看成交记录" })
        .getAttribute("href"),
    ).toBe(
      "/trading/records",
    );
  });

  it("把活跃研究信号加入今日优先队列", async () => {
    apiMocks.fetchSignals.mockResolvedValue([activeSignal]);

    render(<InternalDashboard />);

    await waitFor(() => {
      expect(screen.getByText("有策略信号等待研究确认")).toBeTruthy();
    });

    expect(
      screen.getByText(
        "1 条活跃信号需要确认置信度、标的画像和交易前约束。",
      ),
    ).toBeTruthy();
    expect(screen.getByText("1 条待确认")).toBeTruthy();
    expect(screen.getByRole("link", { name: /有策略信号等待研究确认/ }).getAttribute("href")).toBe(
      "/research/signal-desk?signal_id=signal-1",
    );
    expect(screen.getByRole("link", { name: "去确认研究信号" }).getAttribute("href")).toBe(
      "/research/signal-desk?signal_id=signal-1",
    );
    expect(screen.getByText("1 条活跃信号等待研究确认。")).toBeTruthy();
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
