import { describe, expect, it } from "vitest";

import {
  marketBarTick, marketCandle, marketChartViewport, marketLine, marketVolume, nearMarketHistoryStart, recentMarketChartRange,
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

  it.each([
    ["day", "2026-09-02"], ["week", "2025-12-02"], ["month", "2023-12-02"],
    ["quarter", "2021-12-02"], ["half_year", "2016-12-02"], ["year", "2011-12-02"],
  ] as const)("%s 按自身周期选取初始跨度", (period, start) => {
    const rows = [
      { trade_date: "2010-01-01", close: 10 },
      { trade_date: start, close: 10 },
      { trade_date: "2026-12-02", close: 10 },
    ];
    expect(visibleMarketChartDates(rows, recentMarketChartRange(rows, period)))
      .toEqual({ start, end: "2026-12-02" });
    expect(visibleMarketChartDates(rows.slice(-1), recentMarketChartRange(rows.slice(-1), period)))
      .toEqual({ start: "2026-12-02", end: "2026-12-02" });
  });

  it("分钟窗口按当地交易日期区分，并在早盘少于 90 根时从开盘开始", () => {
    const timeZone = new Intl.DateTimeFormat("sv-SE", {
      timeZone: "America/Los_Angeles", month: "2-digit", day: "2-digit", year: "numeric",
    });
    const rows = Array.from({ length: 121 }, (_, index) => ({
      trade_date: new Date(Date.UTC(2026, 11, 2, 23, index)).toISOString(), close: 10,
    }));
    rows.unshift({ trade_date: "2026-12-01T23:00:00.000Z", close: 10 });
    const minute = recentMarketChartRange(rows, "minute", timeZone);
    const intraday = recentMarketChartRange(rows, "intraday", timeZone);
    expect(visibleMarketChartDates(rows, minute)?.start).toBe(rows[32].trade_date);
    expect(visibleMarketChartDates(rows, intraday)?.start).toBe(rows[1].trade_date);
    expect(visibleMarketChartDates(rows.slice(0, 4), recentMarketChartRange(rows.slice(0, 4), "minute", timeZone))?.start)
      .toBe(rows[1].trade_date);
  });

  it("用短标签显示日历边界和对应聚合周期", () => {
    expect(marketBarTick("2026-01-08", "day", "year")).toBe("2026年");
    expect(marketBarTick("2026-03-12", "week", "day")).toBe("3/12");
    expect(marketBarTick("2026-03-31", "month", "day")).toBe("3月");
    expect(marketBarTick("2026-06-30", "quarter", "month")).toBe("2026Q2");
    expect(marketBarTick("2026-12-02", "half_year", "month")).toBe("2026下");
    expect(marketBarTick("2026-12-02", "year", "month")).toBe("2026");
  });
});
