import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { NotificationProvider } from "@/components/ui/notification";
import {
  createTerminalCashSettlement,
  processCorporateActions,
} from "@/lib/api/corporate-actions";
import type { TradingOverviewRead } from "@/types/trading";

import { TerminalCashSettlementDialog } from "./terminal-cash-settlement-dialog";

vi.mock("@/lib/api/corporate-actions", () => ({
  createTerminalCashSettlement: vi.fn(),
  processCorporateActions: vi.fn(),
}));

const createTerminalCashSettlementMock = vi.mocked(
  createTerminalCashSettlement,
);
const processCorporateActionsMock = vi.mocked(processCorporateActions);

function buildOverview() {
  return {
    context: {
      portfolio_id: "portfolio-1",
      account_id: "account-1",
      trade_date: "2026-07-20",
      broker_type: "simulated",
      environment: "paper",
    },
    accounts: [
      {
        id: "account-1",
        portfolio_id: "portfolio-1",
        name: "A 股模拟账户",
        account_type: "simulated",
        currency: "CNY",
        cash_balance: "1000",
        available_cash: "1000",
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
        quantity: "1000",
        available_quantity: "1000",
        average_cost: "10",
        last_price: "8",
        market_value: "8000",
        industry: "银行",
      },
    ],
  } as unknown as TradingOverviewRead;
}

describe("TerminalCashSettlementDialog", () => {
  beforeEach(() => {
    createTerminalCashSettlementMock.mockReset();
    processCorporateActionsMock.mockReset();
    createTerminalCashSettlementMock.mockResolvedValue({
      id: "action-1",
      instrument_id: "instrument-1",
      action_type: "terminal_cash_settlement",
      provider_code: "official_document_import",
      source_event_id: "terminal:fixture",
      source_hash: "a".repeat(64),
      ex_date: "2026-07-20",
      record_date: "2026-07-20",
      payable_date: "2026-07-20",
      effective_at: "2026-07-20T00:00:00+08:00",
      known_at: "2026-07-20T08:00:00+08:00",
      ingested_at: "2026-07-20T08:00:00+08:00",
      status: "implemented",
      terms: {},
    });
    processCorporateActionsMock.mockResolvedValue([]);
  });

  it("要求权威证据并在登记后触发当前组合处理", async () => {
    const onUpdated = vi.fn().mockResolvedValue(undefined);
    render(
      <NotificationProvider>
        <TerminalCashSettlementDialog
          accessToken="access-token"
          onUpdated={onUpdated}
          overview={buildOverview()}
        />
      </NotificationProvider>,
    );

    fireEvent.click(screen.getByRole("button", { name: "登记终止结算" }));
    expect(screen.getByText("这是不可逆的证券处置事实")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("税前每股现金"), {
      target: { value: "12" },
    });
    fireEvent.change(screen.getByLabelText("税后每股现金"), {
      target: { value: "11.5" },
    });
    fireEvent.change(screen.getByLabelText("权威发布机构"), {
      target: { value: "上海证券交易所" },
    });
    fireEvent.change(screen.getByLabelText("文件编号"), {
      target: { value: "SSE-TERMINAL-001" },
    });
    fireEvent.change(screen.getByLabelText("权威原文 HTTPS 地址"), {
      target: {
        value: "https://www.sse.com.cn/disclosure/terminal-001",
      },
    });
    fireEvent.click(
      screen.getByText(/我已对照权威原文核验证券/),
    );
    fireEvent.click(
      screen.getByRole("button", { name: "登记并触发处理" }),
    );

    await waitFor(() => {
      expect(createTerminalCashSettlementMock).toHaveBeenCalledTimes(1);
    });
    expect(createTerminalCashSettlementMock).toHaveBeenCalledWith(
      "access-token",
      expect.objectContaining({
        market: "CN_A",
        symbol: "600000.SH",
        currency: "CNY",
        gross_cash_per_share: "12",
        net_cash_per_share: "11.5",
        source_document_id: "SSE-TERMINAL-001",
        source_reference:
          "https://www.sse.com.cn/disclosure/terminal-001",
        confirm_authoritative_terms: true,
      }),
    );
    expect(processCorporateActionsMock).toHaveBeenCalledWith(
      "access-token",
      "portfolio-1",
      expect.any(String),
    );
    expect(onUpdated).toHaveBeenCalledTimes(1);
  });
});
