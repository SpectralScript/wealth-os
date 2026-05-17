import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchMarketCalendar: vi.fn(),
  fetchMarketRules: vi.fn(),
  fetchMarketSessions: vi.fn(),
  fetchMarkets: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);

import { MarketOverview } from "./market-overview";

function openSelect(name: string) {
  fireEvent.pointerDown(screen.getByRole("combobox", { name }), {
    button: 0,
    ctrlKey: false,
    pointerId: 1,
    pointerType: "mouse",
  });
}

const market = {
  id: "market-cn",
  code: "CN",
  name: "A Share",
  currency: "CNY",
  timezone: "Asia/Shanghai",
  exchanges: [{ id: "exchange-sse", code: "SSE", name: "Shanghai Stock Exchange" }],
};

describe("市场概览", () => {
  beforeEach(() => {
    apiMocks.fetchMarkets.mockResolvedValue([market]);
    apiMocks.fetchMarketSessions.mockResolvedValue([
      {
        id: "session-am",
        name: "continuous_am",
        start_time: "09:30:00",
        end_time: "11:30:00",
        order: 1,
      },
    ]);
    apiMocks.fetchMarketRules.mockResolvedValue([
      {
        id: "rule-price-limit",
        rule_code: "CN_A_MAIN_PRICE_LIMIT",
        effective_from: "2026-01-01",
        effective_to: null,
        rules: { price_limit_pct: 0.1 },
        exchange: market.exchanges[0],
      },
    ]);
    apiMocks.fetchMarketCalendar.mockResolvedValue([
      {
        id: "calendar-open",
        trade_date: "2026-05-14",
        is_open: true,
        note: "regular trading day",
      },
    ]);
  });

  it("加载月度日历并按代码和交易所筛选规则", async () => {
    render(<MarketOverview accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("A Share")).toBeTruthy();
    });

    fireEvent.change(screen.getByLabelText("月份"), { target: { value: "2026-05" } });

    await waitFor(() => {
      expect(apiMocks.fetchMarketCalendar).toHaveBeenCalledWith("access-token", "CN", {
        month: "2026-05",
      });
    });

    fireEvent.change(screen.getByLabelText("规则代码"), {
      target: { value: "CN_A_MAIN_PRICE_LIMIT" },
    });
    openSelect("交易所");
    fireEvent.click(await screen.findByRole("option", { name: "SSE" }));

    await waitFor(() => {
      expect(apiMocks.fetchMarketRules).toHaveBeenCalledWith("access-token", "CN", {
        exchange: "SSE",
        ruleCode: "CN_A_MAIN_PRICE_LIMIT",
        tradeDate: expect.any(String),
      });
    });
    expect(screen.getAllByText("2026-05-14").length).toBeGreaterThan(0);
  });
});
