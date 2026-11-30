"use client";

import dynamic from "next/dynamic";

import { LoadingState } from "@/components/ui/feedback-state";
import type { MetricPlotSeries } from "@/features/metrics/metric-series";
import type { PerformanceAnalyticsPoint } from "@/types/review";

const HistoryChart = dynamic(() => import("@/features/metrics/metric-series-chart").then((module) => module.MetricSeriesChart), {
  ssr: false, loading: () => <LoadingState>正在打开绩效曲线</LoadingState>,
});

export function PerformanceCurveChart({ points, benchmarkLabel }: {
  points: PerformanceAnalyticsPoint[];
  benchmarkLabel: string | null;
}) {
  const rows = [...points].sort((a, b) => a.performance_date.localeCompare(b.performance_date));
  const start = rows[0]?.performance_date;
  const end = rows.at(-1)?.performance_date;
  if (!start || !end) return null;
  const plots: MetricPlotSeries[] = [{
    id: "twr", name: "组合 TWR", chart: "line", unit: "percent",
    points: rows.map((row) => [row.performance_date, Number(row.cumulative_return)]),
  }];
  if (benchmarkLabel) plots.push({
    id: "benchmark", name: benchmarkLabel, chart: "line", unit: "percent", color: "--warning",
    points: rows.map((row) => [row.performance_date,
      row.benchmark_cumulative_return == null ? null : Number(row.benchmark_cumulative_return)]),
  });
  const drawdown = rows.map((row): [string, number] => [row.performance_date, Number(row.drawdown)]);
  plots.push({
    id: "drawdown", name: "水下回撤", chart: "area", unit: "percent", unitLabel: "回撤", color: "--danger",
    bounds: [drawdown.reduce((min, [, value]) => Math.min(min, value), -0.01), 0], points: drawdown,
  });
  const label = benchmarkLabel
    ? `组合 TWR、${benchmarkLabel}与水下回撤时间序列` : "组合 TWR 与水下回撤时间序列";
  return <HistoryChart key={`${start}:${end}:${benchmarkLabel}`} label={label} range={{ start, end }} plots={plots} compact />;
}
