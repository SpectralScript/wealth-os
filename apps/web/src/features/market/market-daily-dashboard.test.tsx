import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import type { OpenApiSchemas } from "@/types/openapi.generated";

import { dashboardBreadth, IntradayReadout, MarketCloseExample, MarketDailyDashboard } from "./market-daily-dashboard";

vi.mock("next/dynamic", () => ({ default: () => () => null }));

it("模拟反弹只在示例页显示，并标记为模拟数据", () => {
  const { rerender } = render(<MarketDailyDashboard pending={false} error={false} retry={vi.fn()} />);

  expect(screen.getByText("暂无可用的收盘状态")).toBeVisible();
  expect(screen.queryByText("MKT-04 · 下跌后修复")).not.toBeInTheDocument();
  rerender(<MarketCloseExample />);
  expect(screen.getByText("MKT-04 · 下跌后修复")).toBeVisible();
  expect(screen.getByText("模拟数据")).toBeVisible();
  expect(screen.getByText("SD · 市场与行业超跌修复")).toBeVisible();
});

it("收盘广度按确认日截断并保留缺失交易日", () => {
  const observation: OpenApiSchemas["MarketBreadthPointRead"] = {
    trade_date: "2026-11-24", up: 52, down: 48, flat: 0, suspended: 0, advance_ratio: 0.52,
    advance_ratio_5: null, breadth_change_20_5: null, above_ma: { 20: { count: 48, eligible: 100, ratio: 0.48 } },
    extremes: {},
  };
  expect(dashboardBreadth({
    status: "ok", trading_days: ["2026-11-24", "2026-11-25", "2026-11-26"],
    rows: [observation, { ...observation, trade_date: "2026-11-26" }],
  }, "2026-11-25")).toEqual([
    { date: "2026-11-24", ratio: 0.48 }, { date: "2026-11-25", ratio: null },
  ]);
});

it("盘中成交额可比样本不足时保留缺口，并显示有效样本数", () => {
  render(<IntradayReadout data={{
    status: "ready", trade_date: "2026-11-27", checkpoints: [{
      slot: "10:00", status: "observed", point: {
        trade_date: "2026-11-27", observed_at: "2026-11-27T02:00:28Z", stocks: 5000,
        advance_ratio: 0.57, breadth20: 0.48, breadth20_sample: 4900, extreme_down_ratio: 0.01,
        amount_cny: 150e9, comparable_sessions: 19, vr20_same_time: null, leaders: [],
      },
    }, { slot: "11:30", status: "awaiting" }],
  }} />);

  expect(screen.getByText("临时状态")).toBeVisible();
  expect(screen.getByText("10:00:28")).toBeVisible();
  const amount = screen.getByText("同期 19/20 日").closest("td")!;
  expect(within(amount).getByText("—")).toBeVisible();
  expect(screen.getByRole("button", { name: "10:00" })).toHaveAttribute("aria-pressed", "true");
  fireEvent.click(screen.getByRole("button", { name: "11:30" }));
  expect(screen.getByRole("status")).toHaveTextContent("11:30 · 等待采集");
});

const confirmedDay = "2026-11-27";
const closeState: OpenApiSchemas["MarketEnvironmentStateRead"] = {
  market: "M4", long_term: "down", swing: "rebound", sentiment: "repair", risk: "normal",
  reason: "confirmed", missing: [], matches: ["M4"], risk_triggers: [],
  evidence: {
    return60: -0.07, return120: -0.1, return250: -0.15,
    slope5: 0.0065, slope20: -0.002, slope60: -0.001,
    r2_20: 0.53, er20: 0.45, ma20: 1045, ma60: 1090, acc: 0.0085,
    breadth20: 0.48, breadth60: 0.32, advance_ratio5: 0.55, breadth_change5: 0.23,
    high_low_balance20: 0.04, vr20: 1.35, rising_industry_ratio: 0.6, covered_industries: 31,
    premium: 0.011,
    leaders: [{
      symbol: "801080.SI", name: "电子", return20: 0.18, relative20: 0.21,
      top5_persistence: 0.8, above_ma20: 0.65,
    }],
  },
};

it("收盘总览独立展示六维状态，并用同日风险否决覆盖快照风险", () => {
  const environment: OpenApiSchemas["MarketEnvironmentRead"] = {
    status: "ok", trade_date: confirmedDay, state: closeState,
    regime_v5: {
      version: "dimensions-test", market: "M4", labels: ["M4"], proposed: "M4",
      transition: "confirmed", confirmation_days: 3, candidate_days: 0, checks: {}, thresholds: {},
      broad_exit_breadth20: 0.5, sectors: [],
      dimensions: { direction: "down", breadth: "moderate", dispersion: "unknown",
        persistence: "unknown", risk: "normal", repair: "repairing" },
      rotation: { industries: 17, expected_industries: 31, top_k: 5, positive_ratio: null,
        dispersion20: null, top_k_retention: null, rank_spearman: null, quadrant: null },
      measurements: {
        breadth: {}, advance_ratio: null, median_return: null, breadth_change5: 0.12,
        new_low_ratio20: null, new_low_change5: -0.07, up_down_volume_ratio: null, limit_down_ratio: null,
        drawdown60: null, drawdown_percentile: null, volatility_percentile: null, log_slope20: null,
        log_slope60: null, trend_rate20: -0.002, trend_rate60: -0.001, r2_20: null,
        benchmark_overnight_return: null, benchmark_intraday_return: null,
      },
    },
  };
  render(<MarketDailyDashboard environment={environment} pending={false} error={false} retry={vi.fn()}
    risk={{ status: "ok", target_date: confirmedDay, rows: [{ ...riskPoint, status: "veto", triggers: ["limit_down"] }] }} />);
  const dimensions = within(screen.getByRole("region", { name: "六维市场状态" }));
  expect(dimensions.getByRole("link", { name: "查看完整判定" })).toHaveAttribute("href", "#v5-market-regime");
  expect(dimensions.getByText("中短期同向下行")).toBeVisible();
  expect(dimensions.getByText("价格与广度正在修复")).toBeVisible();
  expect(dimensions.getByText("风险否决 · 暂停新增")).toBeVisible();
  expect(dimensions.getAllByText("证据待齐")).toHaveLength(2);
});

const riskPoint: OpenApiSchemas["MarketRiskPointRead"] = {
  trade_date: confirmedDay, status: "normal", triggers: [],
  index: {
    return20: -0.02, volatility20: 0.0321, volatility_baseline: 0.02, atr14_ratio: null,
    downside_volatility20: null, drawdowns: { 60: -0.01 }, regime: null, maximum_drawdown60: -0.18,
  },
  stocks: {
    eligible: 800, extreme_down: 2, extreme_down_ratio: 0.0025, limit_eligible: 800, limit_down: 4,
    limit_down_ratio: 0.005, correlation_eligible: 800, correlation20: 0.2, gap_eligible: 0,
    gap_down_ratio: null, gap_p05: null, gap_median: null, gap_p95: null,
  },
};
const sentimentPoint: OpenApiSchemas["MarketSentimentPointRead"] = {
  trade_date: confirmedDay, phase: null, suspended: 10, missing_limit: 0, atypical_limit: 0, unusable_quote: 0,
  groups: { all: {
    eligible: 800, sealed: 62, limit_down: 4, touched: 78, failed: 16, touch_ratio: 0.0975, failure_ratio: 0.205,
    promotion_count: 2, promotion_eligible: 8, promotion_unavailable: 0, promotion_ratio: 0.25,
    max_streak: 4, streak_lower_bound: false, sealed_return: null, broken_return: null, strong_return: null,
  } },
};
const close = { status: "ok", trade_date: confirmedDay, state: closeState } as const;
const activityPoint: OpenApiSchemas["MarketActivityPointRead"] = {
  trade_date: confirmedDay, amount_cny: 1.8e12, mean_amount_20_cny: 1.2e12, vr20: 1.5,
  volume_band: "high", vr20_percentile_60: 0.82, benchmark_return: -0.015,
  advance_ratio: 0.32, price_volume: "expanded_down",
};

it("历史收盘快照仍可查看观察指标和综合状态，区分最大回撤与距高点", () => {
  const onViewTrend = vi.fn();
  render(<MarketDailyDashboard environment={close} pending={false} error={false} retry={vi.fn()} onViewTrend={onViewTrend}
    activity={{ status: "ok", industry_status: "ok", target_date: confirmedDay, trading_days: [confirmedDay], rows: [activityPoint] }}
    risk={{ status: "ok", rows: [riskPoint], target_date: confirmedDay }}
    sentiment={{ status: "ok", rows: [sentimentPoint], trading_days: [confirmedDay], target_date: confirmedDay }} />);

  const groups = within(screen.getByRole("region", { name: "收盘观察指标" }));
  for (const name of ["趋势方向", "趋势质量", "市场广度", "市场活跃度", "板块结构", "市场情绪", "市场风险"]) {
    expect(groups.getByRole("link", { name })).toBeVisible();
  }
  expect(groups.getByRole("link", { name: "市场活跃度" })).toHaveAttribute("href", "#market-activity-title");
  expect(groups.getByText("1.80 万亿元")).toBeVisible();
  expect(groups.getByText("1.50 倍")).toBeVisible();
  expect(groups.getByText("82%")).toBeVisible();
  expect(groups.getByText("放量下跌")).toBeVisible();
  expect(groups.getByText("-18.00%")).toBeVisible();
  expect(groups.queryByText("-1.00%")).toBeNull();
  expect(groups.getByText("25%")).toBeVisible();
  expect(groups.getByText("20.5%")).toBeVisible();
  expect(groups.getByText("电子")).toBeVisible();
  const regime = within(screen.getByRole("region", { name: "市场状态与风险" }));
  expect(regime.getByText("MKT-04 · 下跌后修复")).toBeVisible();
  expect(regime.getByRole("link", { name: "查看策略路由" })).toHaveAttribute("href", "/quant/routing");
  expect(regime.queryByText("C · 超跌反弹")).toBeNull();
  fireEvent.click(groups.getByRole("link", { name: "趋势质量" }));
  expect(onViewTrend).toHaveBeenCalledWith("quality");
});

it("大盘下跌、局部板块强势、情绪发酵和风险否决可以同时出现", () => {
  render(<MarketDailyDashboard environment={{ ...close, state: {
    ...closeState, market: "M5", swing: "down", sentiment: "ferment", risk: "veto", matches: ["M5", "M2"],
  } }} risk={{ status: "ok", target_date: confirmedDay, rows: [{ ...riskPoint, status: "veto", triggers: ["limit_down"] }] }}
    pending={false} error={false} retry={vi.fn()} />);

  const groups = within(screen.getByRole("region", { name: "收盘观察指标" }));
  expect(groups.getByText("全市场等权 · 长期下跌")).toBeVisible();
  expect(groups.getByText("电子")).toBeVisible();
  expect(groups.getByText("发酵")).toBeVisible();
  expect(groups.getByText("风险否决")).toBeVisible();
  const regime = within(screen.getByRole("region", { name: "市场状态与风险" }));
  expect(regime.getByText("MKT-06 · 系统性风险")).toBeVisible();
  expect(regime.getByText("风险否决")).toBeVisible();
  expect(regime.queryByText("优先研究")).toBeNull();
});

it("遇到错期的成交额或量价状态时保留空缺，只沿用同日快照中的 VR20", () => {
  const yesterday = "2026-11-26";
  render(<MarketDailyDashboard environment={close} activity={{
    status: "ok", industry_status: "ok", target_date: yesterday, trading_days: [yesterday],
    rows: [{ ...activityPoint, trade_date: yesterday }],
  }} pending={false} error={false} retry={vi.fn()} />);
  const groups = within(screen.getByRole("region", { name: "收盘观察指标" }));
  expect(groups.getByText("1.35 倍")).toBeVisible();
  expect(groups.queryByText("1.80 万亿元")).toBeNull();
  expect(groups.queryByText("放量下跌")).toBeNull();
});

it("拒用错期风险及情绪读数，同日风险否决会暂停此前开放的研究方向", () => {
  const yesterday = "2026-11-26";
  const oldRisk: OpenApiSchemas["MarketRiskRead"] = {
    status: "ok", rows: [{ ...riskPoint, trade_date: yesterday, status: "veto" }], target_date: yesterday,
  };
  const oldSentiment: OpenApiSchemas["MarketSentimentRead"] = {
    status: "ok", rows: [{ ...sentimentPoint, trade_date: yesterday }], trading_days: [yesterday], target_date: yesterday,
  };
  const props = { environment: close, pending: false, error: false, retry: vi.fn(), sentiment: oldSentiment };
  const { rerender } = render(<MarketDailyDashboard {...props} risk={oldRisk} />);
  expect(screen.getByRole("link", { name: "查看策略路由" })).toBeVisible();
  expect(screen.queryByText("-18.00%")).toBeNull();
  expect(screen.queryByText("20.5%")).toBeNull();

  rerender(<MarketDailyDashboard {...props} risk={{
    status: "ok", rows: [{ ...riskPoint, status: "veto", triggers: ["limit_down"] }], target_date: confirmedDay,
  }} />);
  expect(screen.getByRole("link", { name: "查看风险依据" })).toBeVisible();
  expect(screen.getByText("跌停比例触及阈值")).toBeVisible();
  expect(screen.queryByText("C · 超跌反弹")).toBeNull();
});

it("收盘刷新失败时保留上次读数并撤下优先研究", () => {
  render(<MarketDailyDashboard environment={close} pending={false} error retry={vi.fn()} />);
  expect(screen.getByText("刷新失败 · 上次快照")).toBeVisible();
  expect(screen.getByText("60 日斜率")).toBeVisible();
  expect(screen.queryByText("C · 超跌反弹")).toBeNull();
});
