import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";

import type { PerformanceRead } from "@/lib/api/portfolio-performance";

import { PerformanceResult } from "./performance-result";

it("展示库提供的修正迪茨、价格基准和金额归因，并回链到同一账单", () => {
  const start = "2026-01-02T15:59:59Z";
  const end = "2026-01-05T15:59:59Z";
  const report: PerformanceRead = {
    query: { portfolio_id: "p", account_id: "a", start_valuation_id: "s", end_valuation_id: "e",
      benchmark_reference_id: "ref", benchmark_symbol: "SAMPLE-INDEX" },
    facts: { batch_id: "b", posting_id: "post", statement_sha256: "statement", trades: [], dividends: [],
      cash_flows: [{ row_number: 10, source_row_hash: "flow", cash_flow_type: "deposit", occurred_at: end, amount: "20000" }] },
    benchmark: { reference_id: "ref", version_id: "version",
      start: { symbol: "SAMPLE-INDEX", trade_date: "2026-01-02", known_at: start, close: "2000", query_hash: "start" },
      end: { symbol: "SAMPLE-INDEX", trade_date: "2026-01-05", known_at: end, close: "2020", query_hash: "end" } },
    source_identity: "source", start_at: start, end_at: end, instrument_labels: { asset: "样本证券" },
    result: {
      schema_version: "wealth-quant.portfolio-period-performance/v1", method: "modified_dietz_elapsed_time",
      start_valuation_hash: "start", end_valuation_hash: "end", start_at: start, end_at: end, base_currency: "CNY",
      start_equity: "119180", end_equity: "139880", net_external_flow: "20000", weighted_capital: "123346.667",
      net_pnl: "700", portfolio_return: "0.005675", benchmark_price_return: "0.01", excess_return: "-0.004325",
      market_and_trade_pnl: { asset: "635" }, gross_dividend: "100", dividend_tax: "20", trading_commission: "10",
      trading_tax: "4.1", other_trading_fee: "0.9", input_hash: "input", performance_hash: "result",
    },
  };
  render(<PerformanceResult report={report} />);
  expect(screen.getByText("组合收益 · 修正迪茨")).toBeTruthy();
  expect(screen.getByText("0.5675%")).toBeTruthy();
  expect(screen.getByText("-0.4325 个百分点")).toBeTruthy();
  expect(screen.getByText("样本证券 价格与成交损益")).toBeTruthy();
  expect(screen.getByText("635")).toBeTruthy();
  expect(screen.getByRole("link", { name: "查看期末估值" }).getAttribute("href")).toBe("/portfolio/performance?portfolio=p&account=a&valuation=e");
  expect(screen.getByRole("link", { name: "查看账单与费用" }).getAttribute("href")).toBe("/decisions/reconciliation?portfolio=p&account=a&batch=b");
});
