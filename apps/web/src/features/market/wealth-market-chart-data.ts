import type { CandlestickData, HistogramData, LineData, WhitespaceData } from "lightweight-charts";
import type { OpenApiSchemas } from "@/types/openapi.generated";

export type WealthMarketChartMode = "price" | "close" | "rsi" | "momentum";
export type WealthMarketPriceView = Extract<WealthMarketChartMode, "price" | "close">;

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
