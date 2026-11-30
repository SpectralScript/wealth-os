"use client";

import { MetricSeriesChart } from "@/features/metrics/metric-series-chart";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type Point = OpenApiSchemas["RotationTrendPointRead"];

export function RotationTrendChart({ points, industry, benchmark }: {
  points: Point[]; industry: string; benchmark: string;
}) {
  const first = points[0];
  const last = points.at(-1);
  if (!first || !last) return null;
  return <figure className="min-w-0">
    <MetricSeriesChart label={`${industry}与${benchmark}的同期收盘走势`} range={{ start: first.day, end: last.day }} compact
      plots={[
        { id: "industry", name: industry, chart: "line", unit: "index", points: points.map((row) => [row.day, row.industry]) },
        { id: "market", name: benchmark, chart: "line", unit: "index", color: "--muted-foreground",
          points: points.map((row) => [row.day, row.market]) },
      ]} />
    <figcaption className="text-xs text-muted-foreground">
      以 {first.day} 的收盘点位设为 100。截至 {last.day}，行业 {last.industry.toFixed(2)}，基准 {last.market.toFixed(2)}。
    </figcaption>
  </figure>;
}
