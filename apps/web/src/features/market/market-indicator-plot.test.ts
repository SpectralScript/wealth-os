import { expect, it } from "vitest";

import type { MetricSeries } from "@/features/metrics/metric-series";

import { metricPlotSeries, metricSourceId } from "@/features/metrics/metric-series";

import { alignFactorAvailability, alignMarketPlot, isMarketPriceOverlay, marketIndicatorPanes, marketIndicatorPlot, marketSeriesPlacement } from "./market-indicator-plot";

it("固定因子披露晚于样本日时，K 线按可知日期对齐并保留原始记录", () => {
  const sample = { date: "2026-11-02", availableOn: "2026-11-05", values: { value: 2 } };
  expect(alignFactorAvailability([sample])[0].date).toBe("2026-11-05");
  expect(sample.date).toBe("2026-11-02");
});

it("按已结束的 K 线周期取最后观测，保留缺值，后续披露不倒填到更早 K 线", () => {
  expect(alignMarketPlot({
    points: [["2026-11-06", 1], ["2026-11-09", 0], ["2026-11-10", 2], ["2026-11-17", null], ["2026-11-23", 4]],
  }, ["2026-11-06", "2026-11-13", "2026-11-20"])).toEqual([
    { time: "2026-11-06", value: 1 }, { time: "2026-11-13", value: 2 }, { time: "2026-11-20" },
  ]);
});

const subject = { scope: "price", symbol: "600000.SH", name: "浦发银行", kind: "stock" } as const;
const priceSourceId = metricSourceId(subject);
const forPrice = (key: string, label: string): MetricSeries => ({ subject, metric: { key, label, unit: "price" } });

it("同口径的内置指标由设置管理，价格区间参考线叠加到主图", () => {
  for (const key of ["close", "ma20", "slope20", "fit20", "volume"]) {
    expect(marketSeriesPlacement(forPrice(key, key), priceSourceId, true)).toBe("built-in");
  }
  expect(marketSeriesPlacement(forPrice("high20", "此前 20 日最高价"), priceSourceId, true)).toBe("main");
  expect(marketSeriesPlacement(forPrice("atr20", "平均真实波幅"), priceSourceId, true)).toBe("pane");
  expect(marketSeriesPlacement(forPrice("close", "比较标的收盘价"), "other", true)).toBe("pane");
});

it("同一标的的 MACD 分量共用副图，其他同单位序列另开副图", () => {
  const choices = [forPrice("macdDif", "快线"), forPrice("atr20", "平均真实波幅"), forPrice("macdDea", "慢线"),
    forPrice("high20", "此前 20 日最高价")];
  const plots = choices.map((item) => marketIndicatorPlot(item, metricPlotSeries(item, []), priceSourceId));
  expect(plots[3].pane).toBeNull();
  expect([...marketIndicatorPanes(plots).values()].map(({ title, indices }) => [title, indices])).toEqual([
    ["指数平滑异同平均线 MACD", [0, 2]], ["平均真实波幅", [1]],
  ]);
});

it("只有同一价格序列的价格位置指标才进入主图", () => {
  const sma: MetricSeries = {
    subject: { scope: "price", symbol: "600000.SH", name: "浦发银行", kind: "stock" },
    metric: { key: "ma20", label: "20 日均线", unit: "price" },
  };
  expect(isMarketPriceOverlay(sma, "600000.SH", "600000.SH")).toBe(true);
  expect(isMarketPriceOverlay(sma, "600000.SH", "600001.SH")).toBe(false);
  expect(isMarketPriceOverlay({ ...sma, metric: { key: "atr20", label: "波动幅度", unit: "price" } }, "same", "same")).toBe(false);
});
