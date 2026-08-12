import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { NotificationProvider } from "@/components/ui/notification";
import type { TradingOverviewRead } from "@/types/trading";

import { TradingPositionsPanel } from "./trading-positions-panel";
import { TradingRecordsPanel } from "./trading-records-panel";

describe("TradingPositionsPanel", () => {
  it("展示公司行动冻结权益、到账模式和人工核对入口", () => {
    const overview = {
      accounts: [
        {
          id: "account-1",
          portfolio_id: "portfolio-1",
          name: "A 股模拟账户",
          account_type: "simulated",
          currency: "CNY",
          cash_balance: "10080",
          available_cash: "10080",
          created_at: "2026-07-20T08:00:00+08:00",
          updated_at: "2026-07-20T08:00:00+08:00",
        },
      ],
      positions: [
        {
          id: "position-1",
          portfolio_id: "portfolio-1",
          account_id: "account-1",
          instrument_id: "instrument-1",
          market: "CN_A",
          symbol: "600000.SH",
          quantity: "1200",
          available_quantity: "1200",
          average_cost: "8.3333",
          last_price: "8",
          market_value: "9600",
          industry: "银行",
        },
      ],
      position_lots: [],
      corporate_action_entitlements: [
        {
          id: "entitlement-1",
          portfolio_id: "portfolio-1",
          account_id: "account-1",
          corporate_action_id: "action-1",
          instrument_id: "instrument-1",
          provider_code: "tushare",
          source_event_id: "event-1",
          source_hash: "a".repeat(64),
          action_type: "dividend_and_stock",
          record_date: "2026-07-18",
          ex_date: "2026-07-19",
          payable_date: "2026-07-20",
          share_delivery_date: "2026-07-20",
          currency: "CNY",
          execution_mode: "simulated",
          status: "reconciliation_required",
          quantity_basis: "1000",
          gross_cash_amount: "100",
          estimated_tax_amount: "20",
          net_cash_amount: "80",
          share_quantity: "200",
          price_adjustment_policy: "raw-corporate-action-ledger-v1",
          input_hash: "b".repeat(64),
          terms: {},
          evidence: {},
          accrued_at: "2026-07-19T08:00:00+08:00",
          settled_at: null,
          created_at: "2026-07-19T08:00:00+08:00",
          updated_at: "2026-07-20T08:00:00+08:00",
          events: [],
          broker_settlements: [
            {
              id: "settlement-1",
              statement_import_id: "statement-1",
              statement_entry_id: "entry-1",
              broker_type: "fixture-broker",
              external_event_id: "ca-event-1",
              settlement_date: "2026-07-20",
              currency: "CNY",
              actual_gross_cash: "100",
              actual_tax: "25",
              actual_cash_in_lieu: "0",
              actual_net_cash: "75",
              actual_share_quantity: "200",
              match_status: "difference",
              review_status: "open",
              review_version: 0,
              differences: [{ field: "withholding_tax" }],
              evidence: {},
              materialized_cash_movement_id: "movement-1",
              resolution_note: null,
              resolved_at: null,
              created_at: "2026-07-20T08:00:00+08:00",
              updated_at: "2026-07-20T08:00:00+08:00",
            },
          ],
        },
      ],
      portfolio_summary: null,
    } as unknown as TradingOverviewRead;

    render(
      <NotificationProvider>
        <TradingPositionsPanel accessToken="access-token" overview={overview} />
      </NotificationProvider>,
    );

    expect(screen.getByText("公司行动权益")).toBeTruthy();
    expect(screen.getAllByText("600000.SH")).toHaveLength(2);
    expect(screen.getByText(/分红送转/)).toBeTruthy();
    expect(screen.getByText("80.00 CNY")).toBeTruthy();
    expect(screen.getByText("+200 股")).toBeTruthy();
    expect(screen.getByText("模拟账本自动入账")).toBeTruthy();
    expect(screen.getByText("需要人工核对")).toBeTruthy();
    expect(screen.getByText(/券商实际 75.00/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "处置差异" })).toBeTruthy();
    expect(
      screen
        .getByRole("link", { name: "检查券商账单与对账记录" })
        .getAttribute("href"),
    ).toBe("/settings/trading-access");
  });
});

describe("TradingRecordsPanel", () => {
  it("空状态不渲染会在窄屏压缩的表头", () => {
    render(
      <TradingRecordsPanel
        overview={{ trades: [], timeline: [] } as unknown as TradingOverviewRead}
      />,
    );

    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.getByRole("heading", { name: "暂无成交记录" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "外部事实时间线" })).toBeTruthy();
  });
});
