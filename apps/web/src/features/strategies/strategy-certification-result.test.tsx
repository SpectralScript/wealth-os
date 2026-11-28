import { render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";

import type { CertificationFinding } from "@/lib/api/strategy-versions";

import { StrategyCertificationResult } from "./strategy-certification-result";

const finding: CertificationFinding = {
  origin: "synthetic", recorded_at: "2025-01-01T00:00:00Z", input_hash: "study", source_identity: "source",
  report: {
    model_version: "study",
    paths: [{
      code: "main", adjusted_p: .04, segments: [{
        code: "holdout", sessions: 30, cumulative: .09, annualized: .20, mean_net: .003, benchmark_excess: .002,
        risk_matched_excess: .001, benchmark_drawdown_improvement: .01, risk_vol_gap: .03,
        max_drawdown: .07, volatility: .20, expected_shortfall: .02, sharpe: 1, sortino: .8,
        calmar: 2, market_beta: .6, cost_rate_sum: .02, mean_turnover: .1, mean_cash_weight: .17, fill_ratio: .85,
      }],
    }],
    checks: [
      { code: "net_edge", passed: true, observed: .0006, threshold: .0004, reason: "历史净收益下界" },
      { code: "stability", passed: false, observed: .5, threshold: .75, reason: "仅一个相邻参数达标" },
    ],
    trades: {
      count: 12, win_rate: .65, payoff: null, profit_factor: 1.15, mean_net: .02,
      lower_mean_net: null, top_gain_fraction: .13, mean_mfe: .05, mean_mae: .02,
      mean_held_sessions: 5, breakdown: { industry: { 电子: { count: 12, mean_net: .02 } } },
    },
    point_in_time_issues: [],
    net_lower: .0006, net_upper: .002,
  },
};

it("保留合成标记、失败邻域和同窗口的基准增量", () => {
  render(<StrategyCertificationResult finding={finding} />);
  expect(screen.getByText("合成示例")).toBeTruthy();
  expect(screen.getByText("1/2 通过")).toBeTruthy();
  expect(screen.getByText("邻近参数稳定性")).toBeTruthy();
  expect(screen.getByText("未通过")).toBeTruthy();
  expect(screen.getByRole("combobox", { name: "比较窗口" }).textContent).toContain("最终保留");
  expect(within(screen.getByRole("table", { name: "策略与对照组" })).getByText("0.2%")).toBeTruthy();
  expect(screen.getByRole("button", { name: "导出验证回执" })).toBeTruthy();
});
