import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import type { OpenApiSchemas } from "@/types/openapi.generated";

import { readLocalMarketRegime } from "./market-monitor-client";
import { MarketRegimeV5Panel } from "./market-regime-v5";

vi.mock("./market-monitor-client", () => ({ readLocalMarketRegime: vi.fn() }));

it("全局下跌时仍能按证券查询局部修复并区分缺失指标", async () => {
  const day = "2026-11-27";
  const data: OpenApiSchemas["MarketRegimeV5Read"] = {
    version: "test-v5", market: "M5", labels: ["M5"], proposed: "M5", transition: "stable",
    confirmation_days: 3, candidate_days: 0, broad_exit_breadth20: 0.5,
    checks: { M5: { weak_breadth: true } }, thresholds: {}, sectors: [],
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

  expect(screen.getByText("M5 · 持续下跌")).toBeTruthy();
  expect(screen.getAllByText("待齐").length).toBeGreaterThan(0);
  const submit = screen.getByRole("button", { name: "查看" });
  expect(submit).toHaveProperty("disabled", true);
  fireEvent.change(screen.getByRole("textbox", { name: "证券局部状态" }), { target: { value: "600000.sh" } });
  fireEvent.click(submit);
  expect(await screen.findByText("M4 · 局部修复")).toBeTruthy();
  expect(readLocalMarketRegime).toHaveBeenCalledWith("sample", "600000.SH", expect.any(AbortSignal));
  expect(screen.getByText("M5 · 持续下跌")).toBeTruthy();
});
