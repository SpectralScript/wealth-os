import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import type { OpenApiSchemas } from "@/types/openapi.generated";

import { MarketRiskPanel } from "./market-risk-panel";

it("当期风险可否决研究信号，旧快照只保留行情参考", async () => {
  const point: OpenApiSchemas["MarketRiskPointRead"] = {
    trade_date: "2026-11-27", status: "veto", triggers: ["drawdown"],
    index: {
      atr14_ratio: 0.02, downside_volatility20: null, drawdowns: { 60: -0.17 },
      regime: "high_vol_down", return20: -0.02, volatility20: 0.035, volatility_baseline: 0.02,
    },
    stocks: {
      eligible: 5000, extreme_down: 2, extreme_down_ratio: 0.0004,
      limit_eligible: 0, limit_down: 0, limit_down_ratio: null,
      correlation_eligible: 4800, correlation20: 0.51,
      gap_eligible: 0, gap_down_ratio: null, gap_p05: null, gap_median: null, gap_p95: null,
    },
  };
  const retry = vi.fn();
  const { rerender } = render(<MarketRiskPanel
    data={{ status: "incomplete", target_date: point.trade_date, rows: [point] }}
    pending={false} error={false} retry={retry} />);
  expect(screen.getByText("暂缓采用研究信号")).toBeTruthy();
  expect(screen.getByText("高波动下跌且 60 日回撤触及阈值")).toBeTruthy();
  expect(screen.queryByRole("table")).toBeNull();
  const history = screen.getByText("近 30 个交易日风险明细");
  fireEvent.click(history);
  expect(await screen.findByRole("table", { name: "近 30 个交易日风险历史" })).toBeTruthy();
  fireEvent.click(history);
  await waitFor(() => expect(screen.queryByRole("table")).toBeNull());
  fireEvent.click(screen.getByRole("button", { name: "重新读取" }));
  expect(retry).toHaveBeenCalledOnce();

  rerender(<MarketRiskPanel
    data={{ status: "loading", target_date: null, rows: [point] }}
    pending={false} error={false} retry={retry} />);
  expect(screen.getByText("证据不足")).toBeTruthy();
  expect(screen.queryByText("暂缓采用研究信号")).toBeNull();
  expect(screen.getByText("中证全指 · 高波动下跌")).toBeTruthy();
});
