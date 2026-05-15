import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchInstruments: vi.fn(),
  fetchMarkets: vi.fn(),
}));

vi.mock("next/link", () => ({
  default: ({
    children,
    href,
    ...props
  }: {
    children: React.ReactNode;
    href: string;
  }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

vi.mock("@/lib/api-client", () => apiMocks);

import { InstrumentList } from "./instrument-list";

const market = {
  id: "market-hk",
  code: "HK",
  name: "Hong Kong",
  currency: "HKD",
  timezone: "Asia/Hong_Kong",
  exchanges: [{ id: "exchange-hkex", code: "HKEX", name: "Hong Kong Exchanges" }],
};

function buildInstrument(index: number) {
  return {
    id: `instrument-${index}`,
    symbol: `${String(index).padStart(5, "0")}.HK`,
    name: `Instrument ${index}`,
    instrument_type: "stock",
    lot_size: 100,
    tick_size: "0.01",
    listing_status: "listed",
    market,
    exchange: market.exchanges[0],
  };
}

describe("InstrumentList", () => {
  beforeEach(() => {
    apiMocks.fetchMarkets.mockResolvedValue([market]);
    apiMocks.fetchInstruments.mockReset();
    apiMocks.fetchInstruments.mockResolvedValue(Array.from({ length: 20 }, (_, index) => buildInstrument(index)));
  });

  it("requests sorted pages with offset-based pagination", async () => {
    render(<InstrumentList accessToken="access-token" />);

    await waitFor(() => {
      expect(apiMocks.fetchInstruments).toHaveBeenCalledWith("access-token", {
        limit: 20,
        offset: 0,
        sort: "market",
      });
    });

    fireEvent.change(screen.getByLabelText("排序"), { target: { value: "-symbol" } });

    await waitFor(() => {
      expect(apiMocks.fetchInstruments).toHaveBeenCalledWith("access-token", {
        limit: 20,
        offset: 0,
        sort: "-symbol",
      });
    });

    fireEvent.click(screen.getByRole("button", { name: "下一页" }));

    await waitFor(() => {
      expect(apiMocks.fetchInstruments).toHaveBeenCalledWith("access-token", {
        limit: 20,
        offset: 20,
        sort: "-symbol",
      });
    });
    expect(screen.getByText("第 2 页")).toBeTruthy();
  });
});
