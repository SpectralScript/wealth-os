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

function openSelect(name: string) {
  fireEvent.pointerDown(screen.getByRole("combobox", { name }), {
    button: 0,
    ctrlKey: false,
    pointerId: 1,
    pointerType: "mouse",
  });
}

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

describe("标的管理", () => {
  beforeEach(() => {
    apiMocks.fetchMarkets.mockResolvedValue([market]);
    apiMocks.fetchInstruments.mockReset();
    apiMocks.fetchInstruments.mockResolvedValue({
      has_next: true,
      items: Array.from({ length: 20 }, (_, index) => buildInstrument(index)),
      limit: 20,
      offset: 0,
      total: 41,
    });
  });

  it("使用基于偏移量的分页请求排序页面", async () => {
    render(<InstrumentList accessToken="access-token" />);

    await waitFor(() => {
      expect(apiMocks.fetchInstruments).toHaveBeenCalledWith("access-token", {
        limit: 20,
        offset: 0,
        sort: "market",
      });
    });

    openSelect("排序");
    fireEvent.click(await screen.findByRole("option", { name: "代码降序" }));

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
    expect(screen.getByText("共 41 条")).toBeTruthy();
  });

  it("接口返回无下一页时禁用下一页", async () => {
    apiMocks.fetchInstruments.mockResolvedValue({
      has_next: false,
      items: [buildInstrument(1)],
      limit: 20,
      offset: 0,
      total: 1,
    });

    render(<InstrumentList accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("共 1 条")).toBeTruthy();
    });

    expect(screen.getByRole<HTMLButtonElement>("button", { name: "下一页" }).disabled).toBe(true);
  });
});
