import { render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";

import type { AdmissionRead } from "@/lib/api/portfolio-admission";

import { PortfolioAdmissionResult } from "./portfolio-admission-result";

const view: AdmissionRead = {
  request: {
    origin: "synthetic", evidence: "独立合成证据",
    inputs: {
      mode: "active", cutoff: "2025-06-27T16:00:00+08:00",
      opening_cash: "20000", positions: [], scenarios: [],
    },
    policy: {
      trade_risk: "0.015", sector_limit: "0.65", theme_limit: "0.6", strategy_limit: "0.4",
      drawdown_limit: "0.1", daily_loss_limit: "0.04", minimum_turnover_value: "300000",
      stress_limit: "0.2",
    },
  },
  input_hash: "sha256:sample",
  source: { git_commit: "a", source_tree_sha256: "b", execution_environment_id: "c" },
  result: {
    model_version: "v1", mode: "cash", maximum_quantity: 0, assumed_sell_delay_sessions: 3,
    position_overlap: { 合成甲: { 直接持有: "0.30", 合成ETF: "0.15" } },
    exposure: { theme: { AI: "0.80" } }, unknown: { theme: "0" },
    gates: [{ layer: "common_driver", status: "veto", reasons: ["theme_budget"] }],
    quantity_limits: { trade_risk: 400, theme: 0 },
    statistics: {
      observations: 0, max_drawdown: null, annualized_volatility: null, downside_deviation: null,
      expected_shortfall_95: null, market_beta: null, mean_turnover: null, cash_ratio: "0.20",
      cash_opportunity_cost: null,
    },
    scenarios: [],
  },
};

it("展示现金观察与共同暴露否决，并保留其他约束的可核对数量", () => {
  render(<PortfolioAdmissionResult report={view} />);
  const summary = screen.getByRole("status");
  expect(within(summary).getByText("现金观察")).toBeTruthy();
  expect(within(summary).getByText("模拟新增上限 0 份")).toBeTruthy();
  expect(within(summary).getByText("情景最早可卖延后 3 个交易日")).toBeTruthy();
  expect(screen.getByText("已有产业专题暴露超限")).toBeTruthy();
  expect(screen.getByRole("table", { name: "产业专题" }).textContent).toContain("80%");
  expect(screen.getByText("400 份")).toBeTruthy();
  expect(screen.getByText("合成ETF 15%", { exact: false })).toBeTruthy();
  expect(screen.getByRole("button", { name: "导出研究底稿与结果" })).toBeTruthy();
});
