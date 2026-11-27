import { describe, expect, it } from "vitest";

import { marketCandle, marketLine, marketVolume, sortMarketChartRows } from "./wealth-market-chart-data";

const first = { trade_date: "2026-11-26", close: 12 };
const final = { trade_date: "2026-11-27", open: 12, high: 13.5, low: 11.8, close: 13, volume: 8123 };

describe("WealthOS 行情图表数据", () => {
  it("按交易日升序去重并采用同日最后一条观测", () => {
    expect(sortMarketChartRows([{ ...final, close: 12 }, first, final])).toEqual([first, final]);
  });

  it("为仅有收盘价的指数保留日期和折线值", () => {
    expect(marketCandle(first)).toEqual({ time: first.trade_date });
    expect(marketLine(first, "close")).toEqual({ time: first.trade_date, value: 12 });
    expect(marketVolume(first, "red", "green", "gray")).toEqual({ time: first.trade_date });
  });

  it("保留完整日 K、成交方向和指标缺口", () => {
    expect(marketCandle(final)).toEqual({ time: final.trade_date, open: 12, high: 13.5, low: 11.8, close: 13 });
    expect(marketVolume(final, "red", "green", "gray")).toEqual({ time: final.trade_date, value: 8123, color: "red" });
    expect(marketVolume({ ...final, close: 12, volume: 0 }, "red", "green", "gray")).toEqual({
      time: final.trade_date, value: 0, color: "gray",
    });
    expect(marketLine({ ...final, rsi_20: NaN }, "rsi_20")).toEqual({ time: final.trade_date });
  });
});
