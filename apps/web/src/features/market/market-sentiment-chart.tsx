"use client";

import { useSession } from "@/features/auth/session-context";
import { MetricSeriesChart } from "@/features/metrics/metric-series-chart";
import type { HistoryMetric, HistorySubject } from "@/features/metrics/metric-series";
import { useIndicatorSeriesTimeline } from "@/features/metrics/use-indicator-series-timeline";
import { todayChinaIsoDate } from "@/lib/time";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type Point = OpenApiSchemas["MarketSentimentRead"]["rows"][number];
const metrics: HistoryMetric[] = [
  { key: "sealed", label: "收盘涨停", unit: "count", chart: "bar" },
  { key: "limit_down", label: "收盘跌停", unit: "count", chart: "bar" },
  { key: "sealed_return.mean", label: "昨日涨停溢价", unit: "percent" },
];
const colors = ["--market-rise", "--market-fall", "--primary"];

export function MarketSentimentChart({ days, rows, group }: {
  days: readonly string[]; rows: readonly Point[]; group: string;
}) {
  const { accessToken, user } = useSession();
  const subject: HistorySubject = { scope: "sentiment", symbol: group, name: "市场情绪" };
  const timeline = useIndicatorSeriesTimeline(metrics.map((metric) => ({ subject, metric })),
    days.at(-1) ?? todayChinaIsoDate(), accessToken, user?.id);
  const plots = timeline.results.map(({ plot }, index) => {
    const points = new Map(plot.points);
    for (const row of rows) {
      const counts = row.groups[group];
      if (counts) points.set(row.trade_date, [counts.sealed, counts.limit_down, counts.sealed_return?.mean][index] ?? null);
    }
    return { ...plot, color: colors[index], points: [...points].sort(([a], [b]) => a.localeCompare(b)) };
  });
  return <MetricSeriesChart key={group} label="涨跌停家数与接力收益历史图" plots={plots} range={timeline.extent}
    history={timeline.history} compact />;
}
