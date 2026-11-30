"use client";

import { MetricSeriesChart } from "@/features/metrics/metric-series-chart";
import type { PolicyCapitalReport } from "@/lib/api/policy-capital";

export function CapitalFlowChart({ rows }: { rows: PolicyCapitalReport["flow_history"] }) {
  const sorted = [...rows].sort((a, b) => a.day.localeCompare(b.day));
  const start = sorted[0]?.day;
  const end = sorted.at(-1)?.day;
  if (!start || !end) return null;
  return <figure className="min-w-0 overflow-hidden">
    <figcaption className="text-sm font-medium">监测池估算净申购</figcaption>
    <MetricSeriesChart label="监测池估算净申购时间序列" range={{ start, end }} compact
      plots={[{ id: "flow", name: "估算净申购", chart: "bar", unit: "amount", colorNegative: "--market-fall",
        points: sorted.map((row) => [row.day, row.cny == null ? null : Number(row.cny)]) }]} />
  </figure>;
}
