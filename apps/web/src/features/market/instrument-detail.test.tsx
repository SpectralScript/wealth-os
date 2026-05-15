import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchInstrument: vi.fn(),
  fetchInstrumentProfile: vi.fn(),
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

import { InstrumentDetail } from "./instrument-detail";

const instrument = {
  id: "instrument-1",
  symbol: "600000.SS",
  name: "浦发银行",
  instrument_type: "stock",
  lot_size: 100,
  tick_size: "0.01",
  listing_status: "listed",
  market: {
    id: "market-cn",
    code: "CN",
    name: "China A Share",
    currency: "CNY",
    timezone: "Asia/Shanghai",
  },
  exchange: {
    id: "exchange-sse",
    code: "SSE",
    name: "Shanghai Stock Exchange",
  },
};

describe("证券详情", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchInstrument.mockResolvedValue(instrument);
    apiMocks.fetchInstrumentProfile.mockResolvedValue({
      instrument,
      daily_bars: [
        {
          id: "bar-1",
          market: "CN",
          symbol: "600000.SS",
          trade_date: "2026-05-15",
          open: "10.5000",
          high: "11.3000",
          low: "10.4000",
          close: "11.2000",
          volume: 12345,
          amount: "138264.0000",
        },
      ],
    });
  });

  it("通过 profile API 展示最近日 K", async () => {
    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    await waitFor(() => {
      expect(apiMocks.fetchInstrumentProfile).toHaveBeenCalledWith(
        "access-token",
        "CN",
        "600000.SS",
      );
    });

    expect(screen.getByRole("heading", { name: "最近日 K" })).toBeTruthy();
    expect(screen.getByText("2026-05-15")).toBeTruthy();
    expect(screen.getByText("收盘价：11.2000")).toBeTruthy();
    expect(screen.getByText("成交量：12345")).toBeTruthy();
  });

  it("没有日 K 时展示空态", async () => {
    apiMocks.fetchInstrumentProfile.mockResolvedValue({
      instrument,
      daily_bars: [],
    });

    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    await waitFor(() => {
      expect(screen.getByText("暂无日 K 数据。")).toBeTruthy();
    });
  });
});
