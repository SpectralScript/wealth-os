import { render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";

import type { ValuationDetails } from "@/lib/api/portfolio-valuations";

import { ValuationReceipt } from "./valuation-receipt";

it("保留估值原值并可回到对应账本、对账及固定链接", () => {
  const time = "2026-01-05T15:59:59.999999Z";
  const receipt: ValuationDetails = {
    id: "valuation", valued_at: time, recorded_at: time, checkpoint_id: "posting", price_version_id: "price",
    valuation_hash: "valuation-hash", total_equity: "139880", portfolio_id: "portfolio", account_id: "account",
    source_identity: "source", state: {},
    business_input: {
      checkpoint: { id: "posting", effective_on: "2026-01-05", opening_id: "opening", opening_version: 1,
        external_import_id: "batch", recorded_at: time },
      price: { reference_id: "ref", version_id: "price", query_hash: "query", history_mode: "complete",
        prices: [{ instrument_id: "stock", symbol: "SAMPLE-STOCK", trade_date: "2026-01-05",
          known_at: time, exchange: "SYN", currency: "CNY", close: "1550" }] },
      fx: { as_of: time }, ledger_hash: "ledger", valued_at: time,
    },
    valuation: {
      schema_version: "wealth-quant.portfolio-valuation-snapshot/v2", portfolio_id: "account",
      portfolio_state_hash: "state", valued_at: time, price_data_version_id: "price", base_currency: "CNY",
      positions: { stock: "12" }, cash: "117455", reference_prices: { stock: "1550" },
      market_values: { stock: "18600" }, total_market_value: "22425", total_equity: "139880",
      weights: { stock: "0.13297" }, valuation_hash: "valuation-hash",
    },
  };
  render(<ValuationReceipt receipt={receipt} currentCheckpoint="opening" />);
  expect(screen.getByText("历史账本版本")).toBeTruthy();
  expect(screen.getByText("139880 CNY")).toBeTruthy();
  const positions = screen.getByRole("list", { name: "持仓估值" });
  expect(within(positions).getByText("1550 CNY")).toBeTruthy();
  expect(within(positions).getByText("18600 CNY · 13.3%")).toBeTruthy();
  expect(screen.getByRole("link", { name: "查看对账回执" }).getAttribute("href")).toBe( "/decisions/reconciliation?portfolio=portfolio&account=account&batch=batch");
  expect(screen.getByRole("link", { name: "估值固定链接" }).getAttribute("href")).toBe( "/portfolio/performance?portfolio=portfolio&account=account&valuation=valuation");
});
