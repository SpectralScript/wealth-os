"use client";

import { MetricSeriesChart } from "@/features/metrics/metric-series-chart";
import type { SentimentStudyDetail } from "@/lib/api/research-judgments";

export function SentimentCycleChart({ rows }: { rows: SentimentStudyDetail["result"]["observations"] }) {
  const start = rows[0]?.day;
  const end = rows.at(-1)?.day;
  if (!start || !end) return null;
  return <MetricSeriesChart label="情绪分值历史走势" range={{ start, end }} compact
    plots={[{ id: "ses", name: "情绪分值 SES", chart: "line", unit: "number", bounds: [0, 100],
      points: rows.map((row) => [row.day, row.cycle?.score ?? null]) }]} />;
}
