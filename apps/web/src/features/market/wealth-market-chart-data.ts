import type { CandlestickData, HistogramData, LineData, WhitespaceData } from "lightweight-charts";
import { shiftIsoDateMonths } from "@/lib/time";
import type { OpenApiSchemas } from "@/types/openapi.generated";

export type WealthMarketChartMode = "price" | "close" | "rsi" | "momentum";
export type WealthMarketPriceView = Extract<WealthMarketChartMode, "price" | "close">;
export type MarketChartDates = { start: string; end: string };
export type MarketLogicalRange = { from: number; to: number };
export type MarketChartViewport = { anchorDate: string; offsets: MarketLogicalRange };
export type MarketChartViewportRef = { current: MarketChartViewport | null };

export type WealthMarketChartRow = {
  trade_date: string;
  close: number | null;
  open?: number | null;
  high?: number | null;
  low?: number | null;
  previous_close?: number | null;
  return_ratio?: number | null;
  volume?: number | null;
  sma_5?: number | null;
  sma_20?: number | null;
  rsi_20?: number | null;
  price_momentum_5?: number | null;
  trend?: OpenApiSchemas["MarketTrendPointRead"] | null;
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

export function recentMarketChartRange(points: readonly WealthMarketChartRow[]): MarketLogicalRange {
  const latest = points.at(-1)?.trade_date;
  const start = latest ? shiftIsoDateMonths(latest, -3) : "";
  const first = Math.max(0, points.findIndex((point) => point.trade_date >= start));
  return { from: first - 0.5, to: points.length + 1.5 };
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

export function marketCandle(row: WealthMarketChartRow): CandlestickData | WhitespaceData {
  const { trade_date: time, open, high, low, close } = row;
  if (!finiteMarketValue(open) || !finiteMarketValue(high) ||
      !finiteMarketValue(low) || !finiteMarketValue(close)) return { time };
  return { time, open, high, low, close };
}

export function marketLine(row: WealthMarketChartRow, field: Exclude<keyof WealthMarketChartRow, "trade_date" | "trend">): LineData | WhitespaceData {
  const value = row[field];
  return finiteMarketValue(value) ? { time: row.trade_date, value } : { time: row.trade_date };
}

export function marketVolume(row: WealthMarketChartRow, rise: string, fall: string, neutral: string): HistogramData | WhitespaceData {
  if (!finiteMarketValue(row.volume) || row.volume < 0) return { time: row.trade_date };
  const change = finiteMarketValue(row.close) && finiteMarketValue(row.open) ? row.close - row.open : 0;
  return { time: row.trade_date, value: row.volume, color: change === 0 ? neutral : change > 0 ? rise : fall };
}
