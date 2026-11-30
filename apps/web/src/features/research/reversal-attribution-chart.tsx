"use client";

import { MetricSeriesChart } from "@/features/metrics/metric-series-chart";
import type { MetricPlotSeries } from "@/features/metrics/metric-series";
import type { OpenApiSchemas } from "@/types/openapi.generated";

const series = [
  ["stock", "个股收益", "--primary"], ["expected", "模型预期", "--muted-foreground"], ["residual", "累计残差", "--chart-4"],
] as const;

export function ReversalAttributionChart({ points }: { points: OpenApiSchemas["ReversalPathRead"][] }) {
  const start = points[0]?.day;
  const end = points.at(-1)?.day;
  if (!start || !end) return null;
  const plots = series.map(([key, name, color]): MetricPlotSeries => ({
    id: key, name, chart: "line", unit: "percent", color, points: points.map((row) => [row.day, row[key]]),
  }));
  return <figure className="min-w-0 overflow-hidden">
    <MetricSeriesChart label="个股、模型预期与累计残差归因" range={{ start, end }} plots={plots} compact />
    <figcaption className="text-xs text-muted-foreground">以异常观察窗口前一日为锚点。曲线使用累计对数收益。</figcaption>
  </figure>;
}
