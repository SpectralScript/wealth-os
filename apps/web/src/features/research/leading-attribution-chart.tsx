"use client";

import { MetricSeriesChart } from "@/features/metrics/metric-series-chart";
import type { MetricPlotSeries } from "@/features/metrics/metric-series";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type Point = OpenApiSchemas["LeadingAttributionPointRead"];
const series = [
  ["total", "个股", "--primary"], ["market", "市场", "--muted-foreground"], ["industry", "行业", "--chart-2"],
  ["other", "截距与风格", "--chart-3"], ["residual", "残差", "--chart-4"],
] as const;
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });

export function LeadingAttributionChart({ points, name }: { points: Point[]; name: string }) {
  const first = points[0];
  const last = points.at(-1);
  if (!first || !last) return null;
  const plots = series.map(([key, label, color]): MetricPlotSeries => ({
    id: key, name: label, chart: "line", unit: "percent", color, points: points.map((row) => [row.day, row[key]]),
  }));
  return <figure className="min-w-0">
    <MetricSeriesChart label={`${name}的残差动量归因`} range={{ start: first.day, end: last.day }} plots={plots} compact />
    <figcaption className="text-xs text-muted-foreground">
      形成窗截至 {last.day}，累计对数收益 {percent.format(last.total)}，其中模型残差 {percent.format(last.residual)}。
    </figcaption>
  </figure>;
}
