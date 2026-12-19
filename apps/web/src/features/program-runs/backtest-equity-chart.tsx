"use client";

import { MetricSeriesChart } from "@/features/metrics/metric-series-chart";
import type { BacktestDrawdownEpisode, BacktestOverviewPoint } from "@/types/program-run";

export function BacktestEquityChart({ points, episode }: {
  points: BacktestOverviewPoint[];
  episode: BacktestDrawdownEpisode | null;
}) {
  const start = points[0]?.trade_date;
  const end = points.at(-1)?.trade_date;
  if (!start || !end) return null;
  const highlight = episode ? { start: episode.peak_date ?? start, end: episode.trough_date } : undefined;
  return <MetricSeriesChart label="逐日收盘权益及最大回撤区间" range={{ start, end }} highlight={highlight} compact tradingSessions
    plots={[{ id: "equity", name: "收盘权益", chart: "line", unit: "money",
      points: points.map((row) => [row.trade_date, Number(row.total_equity)]) },
      { id: "daily", name: "日收益率", chart: "bar", unit: "percent", color: "--market-rise", colorNegative: "--market-fall",
        points: points.map((row) => [row.trade_date, Number(row.return_rate)]) }]} />;
}
