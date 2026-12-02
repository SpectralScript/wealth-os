import type { CandlestickData, HistogramData, LineData, UTCTimestamp, WhitespaceData } from "lightweight-charts";
import { shiftIsoDateMonths } from "@/lib/time";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import type { MarketBarPeriod, MarketMinutePeriod } from "./market-chart-period";

export type WealthMarketChartMode = "price" | "close" | "rsi" | "momentum";
export type WealthMarketPriceView = Extract<WealthMarketChartMode, "price" | "close">;
export type MarketChartDates = { start: string; end: string };
export type MarketLogicalRange = { from: number; to: number };
export type MarketChartViewport = { anchorDate: string; offsets: MarketLogicalRange };
export type MarketChartViewportRef = { current: MarketChartViewport | null };
export type MarketTurnoverField = "volume" | "amount";
export const turnoverAverageTraces = [
  { window: 5, color: "--chart-2" }, { window: 10, color: "--chart-3" }, { window: 20, color: "--chart-4" },
] as const;
const initialRangeMonths: Record<MarketBarPeriod, number> = {
  day: 3, week: 12, month: 36, quarter: 60, half_year: 120, year: 180,
};
const initialMinuteBars = 90;

export type WealthMarketChartRow = {
  trade_date: string;
  close: number | null;
  open?: number | null;
  high?: number | null;
  low?: number | null;
  previous_close?: number | null;
  return_ratio?: number | null;
  volume?: number | null;
  amount?: number | null;
  turnover_averages?: OpenApiSchemas["ChartTurnoverAveragesRead"] | null;
  intraday_volume_price?: OpenApiSchemas["MinuteVolumePricePointRead"];
  volume_price?: OpenApiSchemas["VolumePricePointRead"] | null;
  price_phase?: OpenApiSchemas["PricePhasePointRead"] | null;
  moving_averages?: Record<string, number | null> | null;
  sma_5?: number | null;
  sma_20?: number | null;
  rsi_20?: number | null;
  price_momentum_5?: number | null;
  trend?: OpenApiSchemas["MarketTrendPointRead"] | null;
  candle_patterns?: OpenApiSchemas["CandlePatternTagRead"][] | null;
  trend_stages?: OpenApiSchemas["TrendStageMarkRead"][] | null;
  price_structure?: OpenApiSchemas["PriceStructurePointRead"] | null;
};

export function sortMarketChartRows(rows: readonly WealthMarketChartRow[]) {
  const byDate = new Map(rows.map((row) => [row.trade_date, row]));
  return [...byDate.values()].sort((a, b) => a.trade_date.localeCompare(b.trade_date));
}

export function marketChartViewport(points: readonly WealthMarketChartRow[], range: MarketLogicalRange): MarketChartViewport | null {
  const anchor = Math.max(0, Math.min(points.length - 1, Math.ceil(range.from)));
  const anchorDate = points[anchor]?.trade_date;
  return anchorDate ? { anchorDate, offsets: { from: range.from - anchor, to: range.to - anchor } } : null;
}

export function restoreMarketChartRange(points: readonly WealthMarketChartRow[], viewport: MarketChartViewport | null) {
  if (!viewport) return null;
  const anchor = points.findIndex((point) => point.trade_date === viewport.anchorDate);
  return anchor < 0 ? null : { from: viewport.offsets.from + anchor, to: viewport.offsets.to + anchor };
}

export function recentMarketChartRange(
  points: readonly WealthMarketChartRow[],
  period: MarketBarPeriod | MarketMinutePeriod = "day",
  marketDay?: Intl.DateTimeFormat,
): MarketLogicalRange {
  const latest = points.at(-1)?.trade_date;
  if (!latest) return { from: -0.5, to: 1.5 };
  let first = 0;
  if (period === "minute" || period === "intraday") {
    const localDay = (stamp: string) => marketDay ? marketDay.format(Date.parse(stamp)) : stamp.slice(0, 10);
    const session = localDay(latest);
    const earliest = period === "minute" ? Math.max(0, points.length - initialMinuteBars) : 0;
    first = points.length - 1;
    while (first > earliest && localDay(points[first - 1].trade_date) === session) first--;
  } else {
    const start = shiftIsoDateMonths(latest, -initialRangeMonths[period]);
    first = points.findIndex((point) => point.trade_date >= start);
  }
  return { from: first - 0.5, to: points.length + 1.5 };
}

export function marketBarTick(date: string, period: MarketBarPeriod, boundary: "year" | "month" | "day") {
  const year = date.slice(0, 4);
  const month = Number(date.slice(5, 7));
  if (period === "year") return year;
  if (period === "half_year") return `${year}${month <= 6 ? "上" : "下"}`;
  if (period === "quarter") return `${year}Q${Math.ceil(month / 3)}`;
  if (boundary === "year") return `${year}年`;
  if (boundary === "month" || period === "month") return `${month}月`;
  return `${month}/${Number(date.slice(8, 10))}`;
}

export function visibleMarketChartDates(points: readonly WealthMarketChartRow[], range: MarketLogicalRange): MarketChartDates | null {
  const start = points[Math.max(0, Math.ceil(range.from))]?.trade_date;
  const end = points[Math.min(points.length - 1, Math.floor(range.to))]?.trade_date;
  return start && end && start <= end ? { start, end } : null;
}

export function nearMarketHistoryStart(range: MarketLogicalRange): boolean {
  const prefetchBars = Math.min(64, Math.max(24, (range.to - range.from) * 0.75));
  return range.from <= prefetchBars;
}

export function finiteMarketValue(value: number | null | undefined): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

export function marketChartTime(date: string) {
  return date.includes("T") ? Date.parse(date) / 1000 as UTCTimestamp : date;
}

export function marketCandle(row: WealthMarketChartRow): CandlestickData | WhitespaceData {
  const { open, high, low, close } = row;
  const time = marketChartTime(row.trade_date);
  if (!finiteMarketValue(open) || !finiteMarketValue(high) ||
      !finiteMarketValue(low) || !finiteMarketValue(close)) return { time };
  return { time, open, high, low, close };
}

export function marketLine(row: WealthMarketChartRow, field: "close" | "sma_5" | "sma_20" | "rsi_20" | "price_momentum_5"): LineData | WhitespaceData {
  const value = row[field];
  const time = marketChartTime(row.trade_date);
  return finiteMarketValue(value) ? { time, value } : { time };
}

export function marketVolume(row: WealthMarketChartRow, rise: string, fall: string, neutral: string, field: MarketTurnoverField = "volume"): HistogramData | WhitespaceData {
  const time = marketChartTime(row.trade_date);
  const value = row[field];
  if (!finiteMarketValue(value) || value < 0) return { time };
  const change = finiteMarketValue(row.close) && finiteMarketValue(row.open) ? row.close - row.open : 0;
  return { time, value, color: change === 0 ? neutral : change > 0 ? rise : fall };
}
