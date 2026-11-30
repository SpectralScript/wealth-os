import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import type { PortfolioRiskRead } from "@/lib/api/portfolio-risks";

import { PortfolioRiskResult } from "./portfolio-risk-result";

const valuedAt = "2026-01-05T15:59:59Z";
const report: PortfolioRiskRead = {
  id: "risk", created_at: valuedAt, valuation_id: "value", valued_at: valuedAt, coverage: "partial",
  decision: "blocked", is_current: true, breaches: [],
  inputs: {
    request: { portfolio_id: "p", account_id: "a", valuation_id: "value", price_reference_id: "prices",
      calendar_reference_id: "calendar", limits: { single_security_weight: "0.1", annualized_volatility: "0.2" } },
    valued_at: valuedAt, valuation_hash: "value-hash", checkpoint_id: "checkpoint",
    exposures: [{ instrument_id: "__cash__", symbol: "现金", market_value: "117455", weight: "0.84" }],
    blocker: { code: "risk_price_missing", message: "样本证券缺少一期收盘价。" },
  },
};

it("历史行情不完整时保留冻结暴露，技术值和例外审批不可用", () => {
  render(<PortfolioRiskResult report={report} token="mock" canApprove onApproved={vi.fn()} />);
  expect(screen.getByText("数据不完整")).toBeTruthy();
  expect(screen.getByText("审核未通过")).toBeTruthy();
  expect(screen.getByText("84% · 117455 CNY")).toBeTruthy();
  expect(screen.getByText("样本证券缺少一期收盘价。")).toBeTruthy();
  expect(screen.queryByText("年化波动率")).toBeNull();
  expect(screen.queryByRole("button", { name: "批准限期例外" })).toBeNull();
});

it("已计算且超限时显示独立审批入口和运行引用", () => {
  const ready: PortfolioRiskRead = {
    ...report, coverage: "ready", decision: "review_required", inputs: { ...report.inputs, blocker: null },
    run_id: "worker-run", result_hash: "sha256:" + "1".repeat(64),
    technical: { daily_variance: 0.0001, annualized_volatility: 0.18, daily_var_95: 0.016,
      daily_expected_shortfall_95: 0.02, concentration_hhi: 0.7, variance_contributions: { __cash__: 0 } },
  };
  render(<QueryClientProvider client={new QueryClient()}>
    <PortfolioRiskResult report={ready} token="mock" canApprove onApproved={vi.fn()} />
  </QueryClientProvider>);
  expect(screen.getByText("超出阈值待复核")).toBeTruthy();
  expect(screen.getByText("18%")).toBeTruthy();
  expect(screen.getByRole("link", { name: "查看风险运行" }).getAttribute("href")).toBe("/tasks/runs?runId=worker-run#run-detail");
  expect((screen.getByRole("button", { name: "批准限期例外" }) as HTMLButtonElement).disabled).toBe(true);
});
