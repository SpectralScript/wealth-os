import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  captureLedgerSnapshot: vi.fn(),
  createDailyReview: vi.fn(),
  createMistakeReview: vi.fn(),
  createTradeReview: vi.fn(),
  fetchDailyReviews: vi.fn(),
  fetchLedgerSnapshots: vi.fn(),
  fetchMistakeReviews: vi.fn(),
  fetchMonthlyReviews: vi.fn(),
  fetchPerformanceAnalytics: vi.fn(),
  fetchPerformanceDaily: vi.fn(),
  fetchPortfolios: vi.fn(),
  fetchReviewOverview: vi.fn(),
  fetchReviewWorkspaceOverview: vi.fn(),
  fetchTrades: vi.fn(),
  fetchTradeReviews: vi.fn(),
  generateMonthlyReview: vi.fn(),
  rebuildPerformanceDaily: vi.fn(),
}));

vi.mock("@/lib/api/portfolio", () => apiMocks);
vi.mock("@/lib/api/review", () => apiMocks);
vi.mock("@/lib/api/trading", () => apiMocks);

import { NotificationProvider } from "@/components/ui/notification";

import { ReviewCenter } from "./review-center";

function renderWithNotifications(ui: Parameters<typeof render>[0]) {
  return render(ui, { wrapper: NotificationProvider });
}

function openSelect(name: string) {
  fireEvent.pointerDown(screen.getByRole("combobox", { name }), {
    button: 0,
    ctrlKey: false,
    pointerId: 1,
    pointerType: "mouse",
  });
}

const portfolio = {
  id: "portfolio-1",
  user_id: "user-1",
  name: "复盘组合",
  description: null,
  base_currency: "CNY",
  status: "active",
  created_at: "2026-05-17T08:00:00Z",
  updated_at: "2026-05-17T08:00:00Z",
};

const growthPortfolio = {
  ...portfolio,
  id: "portfolio-2",
  name: "成长组合",
};

const filledTrade = {
  id: "trade-1",
  user_id: "user-1",
  portfolio_id: "portfolio-1",
  account_id: "account-1",
  order_id: "order-1",
  order_plan_id: "plan-1",
  source_type: "strategy_signal",
  source_id: "signal-1",
  broker_type: "simulated",
  execution_id: "exec-1",
  instrument_id: "instrument-1",
  market: "CN",
  symbol: "600000.SS",
  side: "buy",
  quantity: "100.0000",
  reference_price: "10.0000",
  price: "10.0000",
  amount: "1000.0000",
  gross_amount: "1000.0000",
  commission: "1.0000",
  tax: "0.0000",
  fee: "1.0000",
  slippage: "0.0000",
  net_cash_effect: "-1001.0000",
  cost_model_version: "transaction-cost-v1",
  currency: "CNY",
  traded_at: "2026-05-17T09:35:00Z",
  created_at: "2026-05-17T09:35:01Z",
};

const growthTrade = {
  ...filledTrade,
  id: "trade-2",
  portfolio_id: "portfolio-2",
  order_id: "order-2",
  execution_id: "exec-2",
  symbol: "000001.SZ",
  side: "sell",
  price: "11.0000",
};

const dailyReview = {
  id: "daily-1",
  user_id: "user-1",
  portfolio_id: "portfolio-1",
  review_date: "2026-05-17",
  market_summary: "严格执行仓位纪律。",
  discipline_score: 5,
  mood_score: 4,
  key_decisions: ["暂停追高"],
  action_items: ["复查订单费用"],
  created_at: "2026-05-17T18:00:00Z",
  updated_at: "2026-05-17T18:00:00Z",
};

const performance = {
  id: "performance-1",
  portfolio_id: "portfolio-1",
  performance_date: "2026-05-17",
  attribution_type: "total",
  status: "ready",
  model_version: "close-to-close-lot-ledger-v2",
  input_hash: "a".repeat(64),
  dataset_snapshot_id: "snapshot-performance-20260517",
  dataset_release_id: "release-performance-20260517",
  dataset_read_mode: "dataset_snapshot",
  dataset_query_summary: {
    release_alias: "production",
    query_receipt_id: "receipt-performance-20260517",
  },
  generation: 1,
  beginning_equity: "100000.0000",
  ending_equity: "102000.0000",
  cash_flow: "0.0000",
  realized_pnl: "1200.0000",
  unrealized_pnl: "800.0000",
  fee: "6.0000",
  return_rate: "0.02000000",
  attribution: {
    by_instrument: [
      {
        instrument_id: "instrument-1",
        market: "CN",
        industry: "银行",
        symbol: "600000.SS",
        beginning_quantity: "100",
        ending_quantity: "100",
        previous_close: "100",
        ending_close: "120",
        net_pnl: "2000",
        fee: "6",
      },
    ],
    by_strategy: [
      {
        source: "strategy:core_momentum@v2",
        net_pnl: "1800",
        trade_ids: ["trade-1"],
      },
      {
        source: "unassigned_import:position-legacy",
        net_pnl: "200",
        trade_ids: [],
      },
    ],
  },
  data_lineage: {},
  created_at: "2026-05-17T18:10:00Z",
  updated_at: "2026-05-17T18:10:00Z",
};

const performanceAnalytics = {
  portfolio_id: "portfolio-1",
  start: "2025-06-03",
  end: "2026-06-03",
  status: "ready",
  findings: [],
  model_version: "performance-review-v3",
  observation_count: 3,
  excluded_observation_count: 0,
  twr_return: "0.05300000",
  annualized_return: null,
  annualized_volatility: null,
  maximum_drawdown: "0.02500000",
  current_drawdown: "0.01000000",
  drawdown_peak_date: "2026-05-16",
  drawdown_trough_date: "2026-05-17",
  drawdown_recovery_date: null,
  drawdown_recovery_days: null,
  current_drawdown_duration_days: 18,
  money_weighted_return: "0.05100000",
  money_weighted_method: "modified-dietz-date-midpoint-v1",
  net_external_cash_flow: "10000",
  xirr: {
    status: "ready",
    findings: [],
    model_version: "xirr-intraday-cash-flow-v1",
    annualized_return: "0.04800000",
    root_count: 1,
    start_at: "2025-06-03T00:00:00+08:00",
    end_at: "2026-06-03T23:59:59.999999+08:00",
    period_days: "366.000000",
    external_cash_flow_count: 1,
    precise_time_count: 1,
    assumed_time_count: 0,
    closing_fx_estimate_count: 0,
    timing_coverage_ratio: "1.00000000",
    cash_flows: [
      {
        event_type: "opening_valuation",
        occurred_at: "2025-06-03T00:00:00+08:00",
        amount_base: "-100000",
        movement_id: null,
        movement_type: null,
        currency: "CNY",
        original_amount: null,
        timing_source: "valuation_boundary",
        fx_rate: "1",
        fx_rate_record_id: null,
      },
      {
        event_type: "external_cash_flow",
        occurred_at: "2026-01-05T10:15:00+08:00",
        amount_base: "-10000",
        movement_id: "cash-flow-1",
        movement_type: "deposit",
        currency: "CNY",
        original_amount: "10000",
        timing_source: "occurred_at",
        fx_rate: "1",
        fx_rate_record_id: null,
      },
      {
        event_type: "closing_valuation",
        occurred_at: "2026-06-03T23:59:59.999999+08:00",
        amount_base: "115300",
        movement_id: null,
        movement_type: null,
        currency: "CNY",
        original_amount: null,
        timing_source: "valuation_boundary",
        fx_rate: "1",
        fx_rate_record_id: null,
      },
    ],
  },
  best_day_return: "0.04000000",
  worst_day_return: "-0.01904762",
  positive_day_ratio: "0.66666667",
  top_5_positive_return_concentration: "1.00000000",
  benchmark_policy_id: "policy-1",
  benchmark_policy_version: 2,
  benchmark_instrument_id: "benchmark-1",
  benchmark_market: "CN",
  benchmark_symbol: "000300.SH",
  benchmark_return: "0.03100000",
  excess_return: "0.02133851",
  tracking_error: null,
  information_ratio: null,
  benchmark_observation_count: 3,
  monthly_returns: [
    {
      year: 2026,
      month: 5,
      observation_count: 3,
      return_rate: "0.05300000",
      net_pnl: "3000",
      cash_flow: "10000",
    },
  ],
  market_attribution: [
    {
      key: "CN",
      net_pnl: "2500",
      fee: "6",
      gross_pnl: "3500",
      gross_pnl_share: "0.70000000",
      observation_count: 3,
      instrument_count: 2,
    },
    {
      key: "US",
      net_pnl: "500",
      fee: "0",
      gross_pnl: "1500",
      gross_pnl_share: "0.30000000",
      observation_count: 2,
      instrument_count: 1,
    },
  ],
  industry_attribution: [
    {
      key: "银行",
      net_pnl: "2000",
      fee: "6",
      gross_pnl: "3000",
      gross_pnl_share: "0.60000000",
      observation_count: 3,
      instrument_count: 1,
    },
    {
      key: "科技",
      net_pnl: "1000",
      fee: "0",
      gross_pnl: "2000",
      gross_pnl_share: "0.40000000",
      observation_count: 2,
      instrument_count: 2,
    },
  ],
  currency_attribution: [
    {
      key: "CNY",
      net_pnl: "160",
      fee: "2",
      gross_pnl: "160",
      gross_pnl_share: "1",
      observation_count: 2,
      instrument_count: 2,
    },
  ],
  brinson_attribution: {
    status: "ready",
    findings: [],
    model_version: "brinson-fachler-carino-linked-v1",
    methodology: "Brinson-Fachler 日度行业效应与 Carino 主动收益链接。",
    classification_scheme: "TUSHARE_INDUSTRY",
    benchmark_symbol: "000300.SH",
    observation_count: 3,
    covered_observation_count: 3,
    coverage_ratio: "1.00000000",
    portfolio_return: "0.05300000",
    benchmark_return: "0.03100000",
    active_return: "0.02200000",
    allocation_effect: "0.00600000",
    selection_effect: "0.00900000",
    interaction_effect: "0.00200000",
    residual_effect: "0.00500000",
    reconciliation_difference: "0",
    industry_contributions: [
      {
        industry: "银行",
        allocation_effect: "0.00400000",
        selection_effect: "0.00600000",
        interaction_effect: "0.00100000",
        total_effect: "0.01100000",
        observation_count: 3,
      },
      {
        industry: "科技",
        allocation_effect: "0.00200000",
        selection_effect: "0.00300000",
        interaction_effect: "0.00100000",
        total_effect: "0.00600000",
        observation_count: 3,
      },
    ],
    daily_points: [],
    data_lineage: {
      weight_provider: "tushare",
      composition_record_ids: ["weight-1", "weight-2"],
    },
  },
  factor_attribution: {
    status: "ready",
    findings: [],
    model_version: "carino-linked-factor-attribution-v2",
    attribution_mode: "retrospective_frozen_release",
    methodology: "使用每日实际期初持仓和发布版因子收益执行 Carino 几何链接。",
    observation_count: 3,
    configured_observation_count: 3,
    covered_observation_count: 3,
    uncovered_observation_count: 0,
    coverage_ratio: "1.00000000",
    average_instrument_coverage_ratio: "0.96000000",
    model_releases: [
      {
        id: "factor-release-1",
        model_code: "WQ_RESEARCH_20260517_FACTOR01",
        name: "质量横截面模型",
        version: "v1",
        known_at: "2026-05-18T09:00:00+08:00",
        source_hash: "a".repeat(64),
        factor_return_model_version: "categorical-controlled-wls-next-session-v3",
        industry_control_status: "ready",
        categorical_control_statuses: {
          industry: "ready",
          country: "not_applicable",
          fundamental_profitability: "ready",
          fundamental_leverage: "ready",
        },
        used: true,
      },
    ],
    factor_contributions: [
      {
        code: "quality_zscore",
        name: "质量因子",
        return_contribution: "0.01800000",
        activity_share: "0.30000000",
        observation_count: 3,
      },
    ],
    industry_contributions: [
      {
        code: "BANK",
        name: "银行",
        return_contribution: "0.01200000",
        activity_share: "0.20000000",
        observation_count: 3,
      },
    ],
    categorical_control_contributions: [
      {
        code: "fundamental_profitability:high",
        name: "盈利能力 · high",
        control_code: "fundamental_profitability",
        control_name: "盈利能力",
        category_code: "high",
        category_name: "high",
        return_contribution: "0.00400000",
        activity_share: "0.10000000",
        observation_count: 3,
      },
      {
        code: "fundamental_leverage:medium",
        name: "杠杆 · medium",
        control_code: "fundamental_leverage",
        control_name: "杠杆",
        category_code: "medium",
        category_name: "medium",
        return_contribution: "-0.00400000",
        activity_share: "0.10000000",
        observation_count: 3,
      },
    ],
    intercept_contribution: "0.00600000",
    residual_contribution: "0.01700000",
    total_linked_return: "0.05300000",
    reconciliation_difference: "0",
    daily_points: [
      {
        performance_date: "2026-05-15",
        status: "covered",
        release_id: "factor-release-1",
        release_model_code: "WQ_RESEARCH_20260517_FACTOR01",
        total_return: "0.01000000",
        factor_return_contribution: "0.00400000",
        industry_return_contribution: "0.00200000",
        categorical_control_return_contribution: "0.00000000",
        intercept_return_contribution: "0.00100000",
        residual_return_contribution: "0.00300000",
        instrument_coverage_ratio: "0.96000000",
      },
    ],
  },
  points: [
    {
      performance_date: "2026-05-15",
      ending_equity: "100000",
      cash_flow: "0",
      net_pnl: "1000",
      daily_return: "0.01000000",
      cumulative_return: "0.01000000",
      drawdown: "0.00000000",
      benchmark_close: "4000",
      benchmark_daily_return: "0.00500000",
      benchmark_cumulative_return: "0.00500000",
      excess_cumulative_return: "0.00497512",
    },
    {
      performance_date: "2026-05-16",
      ending_equity: "104000",
      cash_flow: "0",
      net_pnl: "4000",
      daily_return: "0.04000000",
      cumulative_return: "0.05040000",
      drawdown: "0.00000000",
      benchmark_close: "4080",
      benchmark_daily_return: "0.02000000",
      benchmark_cumulative_return: "0.02510000",
      excess_cumulative_return: "0.02468052",
    },
    {
      performance_date: "2026-05-17",
      ending_equity: "102000",
      cash_flow: "0",
      net_pnl: "-2000",
      daily_return: "-0.01904762",
      cumulative_return: "0.03039048",
      drawdown: "-0.01904762",
      benchmark_close: "4100",
      benchmark_daily_return: "0.00490196",
      benchmark_cumulative_return: "0.03012500",
      excess_cumulative_return: "0.00025772",
    },
  ],
};

const ledgerSnapshot = {
  id: "ledger-snapshot-1",
  portfolio_id: "portfolio-1",
  snapshot_date: "2026-06-03",
  status: "ready",
  model_version: "portfolio-ledger-eod-v1",
  input_hash: "a".repeat(64),
  generation: 1,
  base_currency: "CNY",
  account_count: 1,
  position_count: 2,
  lot_count: 3,
  fx_rate_count: 1,
  data_lineage: {},
  created_at: "2026-06-03T18:10:00+08:00",
};

const tradeReview = {
  id: "trade-review-1",
  user_id: "user-1",
  portfolio_id: "portfolio-1",
  trade_id: "trade-1",
  review_date: "2026-05-17",
  thesis: "突破后回踩买入。",
  execution_notes: "止损太慢。",
  outcome: "loss",
  lessons: ["缩短止损确认时间"],
  created_at: "2026-05-17T18:30:00Z",
  updated_at: "2026-05-17T18:30:00Z",
};

const mistakeReview = {
  id: "mistake-1",
  user_id: "user-1",
  portfolio_id: "portfolio-1",
  trade_review_id: "trade-review-1",
  mistake_type: "execution_delay",
  severity: "high",
  description: "止损太慢。",
  root_cause: "突破后回踩买入。",
  prevention: "缩短止损确认时间",
  occurred_on: "2026-06-03",
  created_at: "2026-06-03T18:30:00Z",
  updated_at: "2026-06-03T18:30:00Z",
};

const overview = {
  portfolio_id: "portfolio-1",
  start: "2026-06-01",
  end: "2026-06-30",
  daily_review_count: 1,
  trade_count: 1,
  trade_review_count: 1,
  mistake_count: 1,
  open_action_item_count: 2,
  latest_performance_date: "2026-05-17",
  latest_return_rate: "0.02000000",
  total_return_rate: "0.02000000",
  total_realized_pnl: "1200.0000",
  total_unrealized_pnl: "800.0000",
  total_fee: "6.0000",
  net_pnl: "2000.0000",
};

const monthlyReview = {
  id: "monthly-1",
  user_id: "user-1",
  portfolio_id: "portfolio-1",
  year: 2026,
  month: 6,
  summary: "",
  performance_summary: { trading_days: 1, total_return_rate: "0.02000000" },
  attribution_summary: { total_pnl: "2000.0000", fee: "6.0000" },
  mistake_summary: { discipline: 1, execution_delay: 2 },
  action_items: [],
  created_at: "2026-05-17T18:20:00Z",
  updated_at: "2026-05-17T18:20:00Z",
};

describe("复盘", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.setSystemTime(new Date("2026-06-03T10:00:00+08:00"));
    apiMocks.fetchReviewWorkspaceOverview.mockRejectedValue(
      new Error("旧 API 不支持 workspace projection。"),
    );
    apiMocks.fetchPortfolios.mockResolvedValue([portfolio]);
    apiMocks.fetchDailyReviews.mockResolvedValue([]);
    apiMocks.fetchLedgerSnapshots.mockResolvedValue([ledgerSnapshot]);
    apiMocks.fetchMistakeReviews.mockResolvedValue([]);
    apiMocks.fetchMonthlyReviews.mockResolvedValue([]);
    apiMocks.fetchPerformanceAnalytics.mockResolvedValue(performanceAnalytics);
    apiMocks.fetchPerformanceDaily.mockResolvedValue([]);
    apiMocks.fetchTrades.mockResolvedValue([filledTrade]);
    apiMocks.fetchTradeReviews.mockResolvedValue([]);
    apiMocks.fetchReviewOverview.mockResolvedValue(overview);
    apiMocks.createDailyReview.mockResolvedValue(dailyReview);
    apiMocks.createMistakeReview.mockResolvedValue(mistakeReview);
    apiMocks.createTradeReview.mockResolvedValue(tradeReview);
    apiMocks.captureLedgerSnapshot.mockResolvedValue(ledgerSnapshot);
    apiMocks.generateMonthlyReview.mockResolvedValue(monthlyReview);
    apiMocks.rebuildPerformanceDaily.mockResolvedValue({
      ...performance,
      performance_date: "2026-06-03",
    });
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("首屏最多使用两个按工作区裁剪的复盘投影", async () => {
    apiMocks.fetchReviewWorkspaceOverview.mockImplementation(
      (_accessToken: string, filters: { portfolioId?: string }) =>
        Promise.resolve({
          projection_version: "v1",
          cache_key: filters.portfolioId
            ? "review-workspace:v1:user-1:journal:portfolio-1"
            : "review-workspace:v1:user-1:journal:scope",
          as_of: "2026-06-03T10:00:00+08:00",
          workspace: "journal",
          findings: [],
          selected_portfolio_id: "portfolio-1",
          portfolios: [portfolio],
          overview: null,
          daily_reviews: filters.portfolioId ? [dailyReview] : [],
          trades: [],
          trade_reviews: [],
          mistake_reviews: [],
          performance_items: [],
          monthly_reviews: [],
          performance_analytics: null,
          ledger_snapshots: [],
        }),
    );

    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="journal" />);

    expect(await screen.findByText("严格执行仓位纪律。")).toBeTruthy();
    expect(apiMocks.fetchReviewWorkspaceOverview).toHaveBeenCalledTimes(2);
    expect(apiMocks.fetchPortfolios).not.toHaveBeenCalled();
    expect(apiMocks.fetchDailyReviews).not.toHaveBeenCalled();
    expect(apiMocks.fetchReviewOverview).not.toHaveBeenCalled();
  });

  it("加载每日复盘列表和空态", async () => {
    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="journal" />);

    await waitFor(() => {
      expect(apiMocks.fetchDailyReviews).toHaveBeenCalledWith("access-token", {
        portfolioId: "portfolio-1",
        limit: 20,
      });
    });

    expect(screen.getByRole("heading", { name: "复盘" })).toBeTruthy();
    expect(
      screen.getByText(
        "暂无每日复盘记录。先补充当天市场、执行纪律和改进动作，再到交易复盘核对偏差来源。",
      ),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "填写每日复盘" }).getAttribute("href")).toBe(
      "#daily-market-summary",
    );
    expect(screen.getByRole("link", { name: "复盘成交记录" }).getAttribute("href")).toBe(
      "/reviews/decisions",
    );
  });

  it("可以提交每日复盘表单", async () => {
    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="journal" />);

    await screen.findByRole("heading", { name: "暂无每日复盘记录" });

    fireEvent.change(screen.getByLabelText("市场摘要"), {
      target: { value: "严格执行仓位纪律。" },
    });
    fireEvent.change(screen.getByLabelText("纪律评分"), {
      target: { value: "5" },
    });
    fireEvent.change(screen.getByLabelText("改进动作"), {
      target: { value: "复查订单费用" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存复盘记录" }));

    await waitFor(() => {
      expect(apiMocks.createDailyReview).toHaveBeenCalledWith("access-token", {
        portfolio_id: "portfolio-1",
        review_date: "2026-06-03",
        market_summary: "严格执行仓位纪律。",
        discipline_score: 5,
        mood_score: null,
        key_decisions: [],
        action_items: ["复查订单费用"],
      });
    });

    await waitFor(() => {
      expect(screen.getAllByText("严格执行仓位纪律。").length).toBeGreaterThan(0);
    });
  });

  it("可以提交交易复盘表单", async () => {
    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="trades" />);

    await waitFor(() => {
      expect(apiMocks.fetchTrades).toHaveBeenCalledWith("access-token", {
        limit: 20,
      });
      expect(apiMocks.fetchTradeReviews).toHaveBeenCalledWith("access-token", {
        limit: 10,
      });
    });

    openSelect("选择成交");
    fireEvent.click(await screen.findByRole("option", {
      name: "CN 600000.SS / 买入 / 100 @ 10.00",
    }));
    openSelect("结果归类");
    fireEvent.click(await screen.findByRole("option", { name: "亏损" }));
    fireEvent.change(screen.getByLabelText("交易逻辑"), {
      target: { value: "突破后回踩买入。" },
    });
    fireEvent.change(screen.getByLabelText("执行偏差"), {
      target: { value: "止损太慢。" },
    });
    fireEvent.change(screen.getByLabelText("归因结论"), {
      target: { value: "缩短止损确认时间" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存交易复盘" }));

    await waitFor(() => {
      expect(apiMocks.createTradeReview).toHaveBeenCalledWith("access-token", {
        trade_id: "trade-1",
        review_date: "2026-06-03",
        thesis: "突破后回踩买入。",
        execution_notes: "止损太慢。",
        outcome: "loss",
        lessons: ["缩短止损确认时间"],
      });
    });

    expect(await screen.findByText("止损太慢。")).toBeTruthy();
  });

  it("交易复盘为空时提示从成交和流程错误归因开始", async () => {
    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="trades" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无交易复盘" })).toBeTruthy();
    });

    const emptyTradeReviewState = screen
      .getByRole("heading", { name: "暂无交易复盘" })
      .closest('[data-slot="empty"]');
    expect(emptyTradeReviewState).toBeTruthy();
    expect(
      within(emptyTradeReviewState as HTMLElement).getByText(
        "暂无交易复盘。先选择已成交记录，补充交易逻辑、执行偏差和归因结论。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyTradeReviewState as HTMLElement)
        .getByRole("link", { name: "选择成交复盘" })
        .getAttribute("href"),
    ).toBe(
      "#trade-review-trade",
    );
    expect(
      within(emptyTradeReviewState as HTMLElement)
        .getByRole("link", { name: "查看券商流水" })
        .getAttribute("href"),
    ).toBe("/decisions/external-facts");

    expect(screen.getByRole("heading", { name: "暂无错误记录" })).toBeTruthy();
    const emptyMistakeState = screen
      .getByRole("heading", { name: "暂无错误记录" })
      .closest('[data-slot="empty"]');
    expect(emptyMistakeState).toBeTruthy();
    expect(
      within(emptyMistakeState as HTMLElement).getByText(
        "暂无错误记录。若交易复盘发现流程错误，先标记结果归类并记录错误类型，后续用于周期总结复查。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyMistakeState as HTMLElement)
        .getByRole("link", { name: "标记流程错误" })
        .getAttribute("href"),
    ).toBe(
      "#trade-review-outcome",
    );
    expect(
      within(emptyMistakeState as HTMLElement)
        .getByRole("link", { name: "选择成交复盘" })
        .getAttribute("href"),
    ).toBe("#trade-review-trade");
  });

  it("没有可复盘成交时引导到投资决策核对外部事实", async () => {
    apiMocks.fetchTrades.mockResolvedValue([]);

    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="trades" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无可复盘成交" })).toBeTruthy();
    });

    const emptyAvailableTradeState = screen
      .getByRole("heading", { name: "暂无可复盘成交" })
      .closest('[data-slot="empty"]');
    expect(emptyAvailableTradeState).toBeTruthy();
    expect(screen.getByText("当前组合还没有可用于交易复盘的成交事实。先登记并确认券商成交，再补写交易复盘。")).toBeTruthy();
    expect(
      within(emptyAvailableTradeState as HTMLElement)
        .getByRole("link", { name: "查看券商流水" })
        .getAttribute("href"),
    ).toBe(
      "/decisions/external-facts",
    );
    expect((screen.getByRole("button", { name: "保存交易复盘" }) as HTMLButtonElement).disabled).toBe(
      true,
    );
  });

  it("交易复盘标记流程错误时同步生成错误记录", async () => {
    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="trades" />);

    await screen.findByRole("combobox", { name: "选择成交" });
    openSelect("选择成交");
    fireEvent.click(await screen.findByRole("option", {
      name: "CN 600000.SS / 买入 / 100 @ 10.00",
    }));
    openSelect("结果归类");
    fireEvent.click(await screen.findByRole("option", { name: "流程错误" }));
    openSelect("错误类型");
    fireEvent.click(await screen.findByRole("option", { name: "执行延迟" }));
    openSelect("严重程度");
    fireEvent.click(await screen.findByRole("option", { name: "高" }));
    fireEvent.change(screen.getByLabelText("交易逻辑"), {
      target: { value: "突破后回踩买入。" },
    });
    fireEvent.change(screen.getByLabelText("执行偏差"), {
      target: { value: "止损太慢。" },
    });
    fireEvent.change(screen.getByLabelText("归因结论"), {
      target: { value: "缩短止损确认时间" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存交易复盘" }));

    await waitFor(() => {
      expect(apiMocks.createMistakeReview).toHaveBeenCalledWith("access-token", {
        portfolio_id: "portfolio-1",
        trade_review_id: "trade-review-1",
        mistake_type: "execution_delay",
        severity: "high",
        description: "止损太慢。",
        root_cause: "突破后回踩买入。",
        prevention: "缩短止损确认时间",
        occurred_on: "2026-06-03",
      });
    });
    expect(await screen.findByText("执行延迟")).toBeTruthy();
    expect(screen.getByText("高")).toBeTruthy();
    expect(screen.queryByText("execution_delay")).toBeNull();
  });

  it("最近交易复盘使用成交摘要而不是裸交易 ID", async () => {
    apiMocks.fetchTradeReviews.mockResolvedValue([tradeReview]);

    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="trades" />);

    expect(await screen.findByRole("heading", {
      name: "CN 600000.SS / 买入 / 100 @ 10.00",
    })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "trade-1" })).toBeNull();
  });

  it("从成交记录进入交易复盘时预选对应成交", async () => {
    renderWithNotifications(
      <ReviewCenter
        accessToken="access-token"
        initialTradeId="trade-1"
        workspace="trades"
      />,
    );

    await waitFor(() => {
      expect(
        (screen.getByRole("button", { name: "保存交易复盘" }) as HTMLButtonElement).disabled,
      ).toBe(false);
    });

    expect(screen.getByRole("heading", { name: "已选成交记录" })).toBeTruthy();
    expect(screen.getByText("CN 600000.SS / 买入")).toBeTruthy();
    expect(screen.getByText("100 股 @ 10.00 CNY")).toBeTruthy();
    expect(screen.getByText("成交金额")).toBeTruthy();
    expect(screen.getByText("1,000.00 CNY")).toBeTruthy();
    expect(screen.getByText("成本")).toBeTruthy();
    expect(screen.getByText("佣金 1.00 · 税费 0.00 · 滑点 0.00")).toBeTruthy();
    expect(screen.getByText("-1,001.00 CNY")).toBeTruthy();
    expect(screen.queryByText("100.0000 股 @ 10.0000 CNY")).toBeNull();
    expect(screen.queryByText("1000.0000 CNY")).toBeNull();
    expect(screen.getByText("成交时间")).toBeTruthy();
    expect(screen.getByText("2026/5/17 17:35:00")).toBeTruthy();
    expect(screen.getByRole("link", { name: "策略信号" }).getAttribute("href")).toBe(
      "/quant/projects?signal_id=signal-1",
    );
    expect(screen.getByRole("link", { name: "查看关联决策" }).getAttribute("href")).toBe(
      "/decisions/proposals",
    );
    expect(screen.getByRole("link", { name: "查看券商成交" }).getAttribute("href")).toBe(
      "/decisions/external-facts",
    );

    fireEvent.change(screen.getByLabelText("执行偏差"), {
      target: { value: "从成交记录进入后补充归因。" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存交易复盘" }));

    await waitFor(() => {
      expect(apiMocks.createTradeReview).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          trade_id: "trade-1",
          execution_notes: "从成交记录进入后补充归因。",
        }),
      );
    });
    expect(
      (screen.getByRole("button", { name: "保存交易复盘" }) as HTMLButtonElement).disabled,
    ).toBe(false);
  });

  it("成交深链目标不在最近成交列表时按 ID 取回并预选", async () => {
    const archivedTrade = {
      ...filledTrade,
      id: "trade-old",
      symbol: "000001.SZ",
      quantity: "200.0000",
      price: "15.0000",
      amount: "3000.0000",
      fee: "2.0000",
      traded_at: "2026-04-15T09:35:00Z",
    };
    apiMocks.fetchTrades.mockImplementation(
      (_accessToken: string, params?: { id?: string; limit?: number }) => {
        if (params?.id === "trade-old") {
          return Promise.resolve([archivedTrade]);
        }
        return Promise.resolve([filledTrade]);
      },
    );

    renderWithNotifications(
      <ReviewCenter
        accessToken="access-token"
        initialTradeId="trade-old"
        workspace="trades"
      />,
    );

    await waitFor(() => {
      expect(apiMocks.fetchTrades).toHaveBeenCalledWith("access-token", {
        id: "trade-old",
        limit: 1,
      });
    });

    expect(await screen.findByText("CN 000001.SZ / 买入")).toBeTruthy();
    expect(screen.getByText("200 股 @ 15.00 CNY")).toBeTruthy();
    expect(
      (screen.getByRole("button", { name: "保存交易复盘" }) as HTMLButtonElement).disabled,
    ).toBe(false);
  });

  it("最近成交下拉只展示当前组合成交", async () => {
    apiMocks.fetchPortfolios.mockResolvedValue([portfolio, growthPortfolio]);
    apiMocks.fetchTrades.mockResolvedValue([filledTrade, growthTrade]);

    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="trades" />);

    await screen.findByRole("combobox", { name: "选择成交" });
    openSelect("选择成交");
    expect(await screen.findByRole("option", {
      name: "CN 600000.SS / 买入 / 100 @ 10.00",
    })).toBeTruthy();
    expect(screen.queryByRole("option", {
      name: "CN 000001.SZ / 卖出 / 100 @ 11.00",
    })).toBeNull();
    fireEvent.keyDown(document.body, { key: "Escape" });

    openSelect("组合");
    fireEvent.click(await screen.findByRole("option", { name: "成长组合" }));

    await screen.findByRole("combobox", { name: "选择成交" });
    openSelect("选择成交");
    expect(await screen.findByRole("option", {
      name: "CN 000001.SZ / 卖出 / 100 @ 11.00",
    })).toBeTruthy();
    expect(screen.queryByRole("option", {
      name: "CN 600000.SS / 买入 / 100 @ 10.00",
    })).toBeNull();
  });

  it("成交列表刷新后清空不再存在的交易复盘成交", async () => {
    apiMocks.fetchTrades.mockResolvedValueOnce([filledTrade]).mockResolvedValueOnce([]);

    const { rerender } = renderWithNotifications(
      <ReviewCenter accessToken="access-token" workspace="trades" />,
    );

    await screen.findByRole("combobox", { name: "选择成交" });
    openSelect("选择成交");
    fireEvent.click(await screen.findByRole("option", {
      name: "CN 600000.SS / 买入 / 100 @ 10.00",
    }));
    expect(
      (screen.getByRole("button", { name: "保存交易复盘" }) as HTMLButtonElement).disabled,
    ).toBe(false);

    rerender(<ReviewCenter accessToken="next-access-token" workspace="trades" />);

    await waitFor(() => {
      expect(apiMocks.fetchTrades).toHaveBeenCalledWith("next-access-token", {
        limit: 20,
      });
    });

    await waitFor(() => {
      expect(
        (screen.getByRole("button", { name: "保存交易复盘" }) as HTMLButtonElement).disabled,
      ).toBe(true);
    });
  });

  it("切换组合后按当前组合加载和保存复盘", async () => {
    apiMocks.fetchPortfolios.mockResolvedValue([portfolio, growthPortfolio]);

    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="journal" />);

    await waitFor(() => {
      expect(apiMocks.fetchDailyReviews).toHaveBeenCalledWith("access-token", {
        portfolioId: "portfolio-1",
        limit: 20,
      });
    });

    openSelect("组合");
    fireEvent.click(await screen.findByRole("option", { name: "成长组合" }));

    await waitFor(() => {
      expect(apiMocks.fetchDailyReviews).toHaveBeenCalledWith("access-token", {
        portfolioId: "portfolio-2",
        limit: 20,
      });
      expect(apiMocks.fetchPerformanceDaily).toHaveBeenCalledWith("access-token", {
        portfolioId: "portfolio-2",
        attributionType: "total",
        limit: 20,
      });
    });

    fireEvent.change(screen.getByLabelText("市场摘要"), {
      target: { value: "切换组合后复盘。" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存复盘记录" }));

    await waitFor(() => {
      expect(apiMocks.createDailyReview).toHaveBeenCalledWith(
        "access-token",
        expect.objectContaining({
          portfolio_id: "portfolio-2",
          review_date: "2026-06-03",
        }),
      );
    });
  });

  it("展示绩效分析摘要并生成周期总结", async () => {
    apiMocks.fetchPerformanceDaily.mockResolvedValue([performance]);

    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="performance" />);

    expect((await screen.findAllByText("2.00%")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("1,200.00").length).toBeGreaterThan(0);
    expect(screen.queryByText("1200.0000")).toBeNull();
    expect(screen.queryByRole("heading", { name: "每日复盘记录" })).toBeNull();
    expect(screen.getByText("账本已对账")).toBeTruthy();
    expect(screen.getByText("治理快照 snapshot")).toBeTruthy();
    expect(screen.getByText("600000.SS")).toBeTruthy();
    expect(screen.getByText("策略与持仓来源")).toBeTruthy();
    expect(screen.getByText("core_momentum · v2")).toBeTruthy();
    expect(screen.getByText("迁移持仓（未分配）")).toBeTruthy();
    expect(screen.getByText("区间 TWR")).toBeTruthy();
    expect(screen.getAllByText("5.30%").length).toBeGreaterThan(0);
    expect(screen.getByText("资金加权收益")).toBeTruthy();
    expect(screen.getByText("5.10%")).toBeTruthy();
    expect(screen.getByText("年化 XIRR")).toBeTruthy();
    expect(screen.getByText("4.80%")).toBeTruthy();
    expect(screen.getByRole("table", { name: "XIRR 现金流证据" })).toBeTruthy();
    expect(screen.getByText("日内时间完整")).toBeTruthy();
    expect(screen.getByText("最大回撤恢复")).toBeTruthy();
    fireEvent.mouseDown(screen.getByRole("tab", { name: "月度收益" }), { button: 0 });
    expect(screen.getByRole("table", { name: "月度收益矩阵" })).toBeTruthy();
    fireEvent.mouseDown(screen.getByRole("tab", { name: "盈亏来源" }), { button: 0 });
    expect(screen.getByRole("heading", { name: "区间盈亏归因" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "按市场" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "按行业" })).toBeTruthy();
    expect(screen.getByRole("meter", { name: "CN 绝对盈亏活动占比" })).toBeTruthy();
    expect(screen.getByRole("meter", { name: "银行 绝对盈亏活动占比" })).toBeTruthy();
    fireEvent.mouseDown(screen.getByRole("tab", { name: "主动收益" }), { button: 0 });
    expect(screen.getByRole("heading", { name: "Brinson 主动收益归因" })).toBeTruthy();
    expect(screen.getByText("主动收益已对账")).toBeTruthy();
    expect(screen.getByText("配置效应")).toBeTruthy();
    expect(screen.getByText("选择效应")).toBeTruthy();
    expect(screen.getByRole("table", { name: "Brinson 行业主动收益贡献" })).toBeTruthy();
    fireEvent.mouseDown(screen.getByRole("tab", { name: "因子贡献" }), { button: 0 });
    expect(screen.getByRole("heading", { name: "持有期因子归因" })).toBeTruthy();
    expect(screen.getByText("归因已对账")).toBeTruthy();
    expect(screen.getByText("质量因子")).toBeTruthy();
    expect(screen.getByRole("meter", { name: "质量因子 因子归因活动占比" })).toBeTruthy();
    expect(screen.getByText("国家与基本面控制")).toBeTruthy();
    expect(screen.getByText("盈利能力 · high")).toBeTruthy();
    expect(
      screen.getByRole("meter", {
        name: "盈利能力 · high 因子归因活动占比",
      }),
    ).toBeTruthy();
    expect(screen.getAllByText("未解释收益").length).toBeGreaterThan(0);
    expect(screen.getByText("前 5 上涨日集中度")).toBeTruthy();
    expect(screen.getByText("最大回撤")).toBeTruthy();
    expect(screen.getByText("CN:000300.SH 收益")).toBeTruthy();
    expect(
      await screen.findByRole("region", {
        name: "组合 TWR、CN:000300.SH与水下回撤时间序列",
      }),
    ).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "近 3 月" }));
    await waitFor(() => {
      expect(apiMocks.fetchPerformanceAnalytics).toHaveBeenCalledWith("access-token", {
        portfolioId: "portfolio-1",
        start: "2026-03-03",
        end: "2026-06-03",
      });
    });

    expect(screen.getByText("账本快照与历史恢复")).toBeTruthy();
    expect(screen.getByText(/1 个账户 \/ 2 个持仓 \/ 3 个批次/)).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "重建所选日期绩效" }));
    await waitFor(() => {
      expect(apiMocks.rebuildPerformanceDaily).toHaveBeenCalledWith("access-token", {
        portfolio_id: "portfolio-1",
        performance_date: "2026-06-03",
      });
    });
    expect(await screen.findByText("今日绩效已从收盘行情和账本快照重建。")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "冻结今日账本" }));
    await waitFor(() => {
      expect(apiMocks.captureLedgerSnapshot).toHaveBeenCalledWith("access-token", {
        portfolio_id: "portfolio-1",
        snapshot_date: "2026-06-03",
      });
    });
    expect(await screen.findByText("今日账户、持仓和批次账本已冻结。")).toBeTruthy();

    fireEvent.click(screen.getByLabelText("绩效重建日期"));
    fireEvent.click(screen.getByRole("button", { name: "2026-06-02" }));
    expect(
      screen.getByText("所选日期没有快照时，系统会拒绝历史重建并保留原有绩效。"),
    ).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "重建所选日期绩效" }));
    await waitFor(() => {
      expect(apiMocks.rebuildPerformanceDaily).toHaveBeenLastCalledWith("access-token", {
        portfolio_id: "portfolio-1",
        performance_date: "2026-06-02",
      });
    });

    await waitFor(() => {
      expect(
        (screen.getByRole("button", { name: "生成周期总结" }) as HTMLButtonElement).disabled,
      ).toBe(false);
    });
    fireEvent.click(screen.getByRole("button", { name: "生成周期总结" }));

    await waitFor(() => {
      expect(apiMocks.generateMonthlyReview).toHaveBeenCalledWith("access-token", {
        portfolio_id: "portfolio-1",
        year: 2026,
        month: 6,
      });
    });
    expect(await screen.findByText("周期总结已生成。")).toBeTruthy();
  });

  it("绩效分析为空时给出数据、复盘和周期总结下一步", async () => {
    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="performance" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无绩效归因数据" })).toBeTruthy();
    });

    const emptyAttributionState = screen
      .getByRole("heading", { name: "暂无绩效归因数据" })
      .closest('[data-slot="empty"]');
    expect(emptyAttributionState).toBeTruthy();
    expect(
      within(emptyAttributionState as HTMLElement).getByText(
        "暂无绩效归因数据。先同步成交、资金和费用，再回到交易复盘核对收益来源。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyAttributionState as HTMLElement)
        .getByRole("link", { name: "同步成交与资金" })
        .getAttribute("href"),
    ).toBe("/data/sources");
    expect(
      within(emptyAttributionState as HTMLElement)
        .getByRole("link", { name: "查看交易复盘" })
        .getAttribute("href"),
    ).toBe("/reviews/decisions");
    expect(screen.getByRole("heading", { name: "暂无日度绩效" })).toBeTruthy();
    const emptyDailyPerformanceState = screen
      .getByRole("heading", { name: "暂无日度绩效" })
      .closest('[data-slot="empty"]');
    expect(emptyDailyPerformanceState).toBeTruthy();
    expect(
      within(emptyDailyPerformanceState as HTMLElement).getByText(
        "暂无日度绩效。先同步成交与资金形成权益曲线，再用每日复盘解释单日波动。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyDailyPerformanceState as HTMLElement)
        .getByRole("link", { name: "查看每日复盘" })
        .getAttribute("href"),
    ).toBe("/reviews/periodic");
    expect(
      within(emptyDailyPerformanceState as HTMLElement)
        .getByRole("link", { name: "同步成交与资金" })
        .getAttribute("href"),
    ).toBe("/data/sources");
    expect(screen.getByRole("heading", { name: "暂无周期总结" })).toBeTruthy();
    expect(
      (screen.getByRole("button", { name: "生成周期总结" }) as HTMLButtonElement).disabled,
    ).toBe(true);
    const emptyMonthlyReviewState = screen
      .getByRole("heading", { name: "暂无周期总结" })
      .closest('[data-slot="empty"]');
    expect(emptyMonthlyReviewState).toBeTruthy();
    expect(
      within(emptyMonthlyReviewState as HTMLElement).getByText(
        "暂无周期总结。先同步成交与资金并补齐交易复盘，形成日度绩效后再生成可回看的月度结论。",
      ),
    ).toBeTruthy();
    expect(
      within(emptyMonthlyReviewState as HTMLElement)
        .getByRole("link", { name: "同步成交与资金" })
        .getAttribute("href"),
    ).toBe("/data/sources");
    expect(
      within(emptyMonthlyReviewState as HTMLElement)
        .getByRole("link", { name: "查看交易复盘" })
        .getAttribute("href"),
    ).toBe("/reviews/decisions");
    expect(
      within(emptyMonthlyReviewState as HTMLElement).queryByRole("link", {
        name: "生成周期总结",
      }),
    ).toBeNull();
  });

  it("复盘总览展示 ReviewHub 摘要且不渲染编辑表单", async () => {
    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="overview" />);

    expect(await screen.findByText("本期复盘总览")).toBeTruthy();
    expect(screen.getByText("2.00%")).toBeTruthy();
    expect(screen.getByText("2 项")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "待办事项" })).toBeTruthy();
    expect(screen.getByRole("link", { name: /复盘改进动作尚未完成/ }).getAttribute("href")).toBe(
      "/reviews/periodic",
    );
    expect(screen.queryByRole("button", { name: "保存复盘记录" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "交易复盘" })).toBeNull();
  });

  it("复盘总览为空时提示先补复盘和绩效证据", async () => {
    apiMocks.fetchReviewOverview.mockResolvedValue(null);

    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="overview" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无复盘总览" })).toBeTruthy();
    });

    const emptyOverviewState = screen
      .getByRole("heading", { name: "暂无复盘总览" })
      .closest('[data-slot="empty"]');
    expect(emptyOverviewState).toBeTruthy();
    expect(
      within(emptyOverviewState as HTMLElement).getByText(
        "暂无复盘总览。先补齐每日复盘、交易复盘和绩效数据，再回到这里检查本月收益、错误记录和待完成事项。",
      ),
    ).toBeTruthy();
    expect(screen.queryByText("暂无复盘总览。")).toBeNull();
    expect(
      within(emptyOverviewState as HTMLElement)
        .getByRole("link", { name: "填写每日复盘" })
        .getAttribute("href"),
    ).toBe(
      "/reviews/periodic",
    );
    expect(
      within(emptyOverviewState as HTMLElement)
        .getByRole("link", { name: "查看交易复盘" })
        .getAttribute("href"),
    ).toBe("/reviews/decisions");
    expect(
      within(emptyOverviewState as HTMLElement)
        .getByRole("link", { name: "查看绩效分析" })
        .getAttribute("href"),
    ).toBe(
      "/reviews/attribution",
    );
  });

  it("绩效分析页面展示已生成周期总结", async () => {
    apiMocks.fetchMonthlyReviews.mockResolvedValue([monthlyReview]);

    renderWithNotifications(<ReviewCenter accessToken="access-token" workspace="performance" />);

    expect(await screen.findByText("周期总结")).toBeTruthy();
    expect(await screen.findByText("2026 年 6 月")).toBeTruthy();
    expect(screen.getByText("交易日 1 天 / 错误 3 项")).toBeTruthy();
    expect(screen.getByText("错误分布：纪律偏差 1 项、执行延迟 2 项")).toBeTruthy();
  });
});
