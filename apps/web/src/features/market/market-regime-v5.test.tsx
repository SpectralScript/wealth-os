import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import type { OpenApiSchemas } from "@/types/openapi.generated";

import { readLocalMarketRegime } from "./market-monitor-client";
import { MarketRegimeV5Panel } from "./market-regime-v5";

vi.mock("./market-monitor-client", async (importOriginal) => ({
  ...await importOriginal<typeof import("./market-monitor-client")>(),
  readLocalMarketRegime: vi.fn(),
}));

it("全市场下跌时仍能查询个股修复，并显示个股专用编号", async () => {
  const day = "2026-11-27";
  const data: OpenApiSchemas["MarketRegimeV5Read"] = {
    version: "test-v5", market: "M5", labels: ["M5"], proposed: "M5", transition: "stable",
    dimensions: { direction: "down", breadth: "narrow", dispersion: "high", persistence: "persistent",
      risk: "unknown", repair: "exhaustion" },
    indicator_readings: { trend20: "steady_down", trend60: "unknown", participation: "narrow_up",
      repair: "easing", stress: "unknown", return_structure: "offsetting" },
    confirmation_days: 3, candidate_days: 0, broad_exit_breadth20: 0.5,
    checks: { M5: { weak_breadth: true } }, thresholds: {}, sectors: [],
    rules: { M5: { weak_breadth: {
      label: "20 日均线广度", observed: 0.27, threshold: 0.35, operator: "le", passed: true, unit: "percent",
    } } },
    rotation: { industries: 0, top_k: 5, positive_ratio: null, dispersion20: null, top_k_retention: null, rank_spearman: null, quadrant: null },
    measurements: {
      breadth: {}, advance_ratio: null, median_return: null, breadth_change5: null,
      new_low_ratio20: null, new_low_change5: null, up_down_volume_ratio: null, limit_down_ratio: null,
      drawdown60: null, drawdown_percentile: null, volatility_percentile: null,
      log_slope20: null, log_slope60: null, trend_rate20: null, trend_rate60: null, r2_20: null,
      benchmark_overnight_return: null, benchmark_intraday_return: null,
    },
  };
  vi.mocked(readLocalMarketRegime).mockResolvedValue({
    trade_date: day, state: { symbol: "600000.SH", name: "600000.SH", labels: ["M4"],
      trend_rate20: -0.001, absolute_return20: -0.1, relative_log_return20: null },
  });
  render(<QueryClientProvider client={new QueryClient()}><MarketRegimeV5Panel data={data} tradeDate={day} token="sample" /></QueryClientProvider>);

  const global = within(screen.getByRole("region", { name: "全市场状态" }));
  expect(global.getByRole("tab", { name: /MKT-05 · 持续下跌.*当前已确认/ })).toBeTruthy();
  const rule = within(global.getByRole("row", { name: /20 日均线广度/ }));
  expect(rule.getByText("≤ 35%")).toBeTruthy();
  expect(rule.getByText("27%")).toBeTruthy();
  const dimensions = within(screen.getByRole("region", { name: "六维市场状态" }));
  for (const [index, name] of ["方向", "广度", "分化", "持续性", "风险", "修复"].entries()) {
    expect(dimensions.getByRole("heading", { name: `MKT-DIM-0${index + 1} · ${name}` })).toBeTruthy();
  }
  expect(dimensions.getByText("中短期同向下行")).toBeTruthy();
  expect(dimensions.getByText("主线较稳定")).toBeTruthy();
  expect(dimensions.getByText("风险证据待齐")).toBeTruthy();
  expect(dimensions.getByText("抛压减弱 · 修复待确认")).toBeTruthy();
  expect(dimensions.getByText(/20 日下行且路径较平稳/)).toBeTruthy();
  expect(dimensions.getByText("指数上涨，个股参与偏弱")).toBeTruthy();
  expect(dimensions.getAllByText(/对数价格变异中可由线性趋势解释的比例/)).toHaveLength(2);
  expect(screen.getByRole("table", { name: "中证全指当日与近 20 日对数收益" })).toBeTruthy();
  expect(screen.getByText(/隔夜与日内相互抵消/)).toBeTruthy();
  expect(screen.getAllByText("待齐").length).toBeGreaterThan(0);
  const submit = screen.getByRole("button", { name: "查看" });
  expect(submit).toHaveProperty("disabled", true);
  fireEvent.change(screen.getByRole("textbox", { name: "个股状态" }), { target: { value: "600000.sh" } });
  fireEvent.click(submit);
  const security = within(screen.getByRole("region", { name: "证券局部状态" }));
  expect(await security.findByRole("tab", { name: /STK-02 · 个股修复.*当日命中/ })).toBeTruthy();
  expect(readLocalMarketRegime).toHaveBeenCalledWith("sample", "600000.SH", expect.any(AbortSignal));
  expect(global.getByRole("tab", { name: /MKT-05 · 持续下跌.*当前已确认/ })).toBeTruthy();
});
