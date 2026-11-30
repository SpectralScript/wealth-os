import { describe, expect, it } from "vitest";

import {
  marketCandle, marketChartViewport, marketLine, marketVolume, nearMarketHistoryStart, recentMarketChartRange,
  restoreMarketChartRange, sortMarketChartRows, visibleMarketChartDates,
} from "./wealth-market-chart-data";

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

  it("补入旧日线时按交易日恢复视窗和小数偏移", () => {
    const viewport = marketChartViewport([first, final], { from: 0.25, to: 4.5 });
    const earlier = [{ trade_date: "2026-11-23", close: 10 }, { trade_date: "2026-11-24", close: 11 }];
    expect(restoreMarketChartRange([...earlier, first, final], viewport)).toEqual({ from: 2.25, to: 6.5 });
    expect(restoreMarketChartRange(earlier, viewport)).toBeNull();
  });

  it("初始显示近期交易日，靠近已有历史边界时才继续补页", () => {
    const rows = Array.from({ length: 240 }, (_, index) => ({
      trade_date: new Date(Date.UTC(2026, 2, 3 + index)).toISOString().slice(0, 10), close: 10,
    }));
    const range = recentMarketChartRange(rows);
    expect(visibleMarketChartDates(rows, range)).toEqual({ start: "2026-07-28", end: "2026-10-28" });
    expect(nearMarketHistoryStart(range)).toBe(false);
    expect(nearMarketHistoryStart({ from: 35, to: 105 })).toBe(true);
    expect(nearMarketHistoryStart({ from: 25, to: 35 })).toBe(false);
  });
});
