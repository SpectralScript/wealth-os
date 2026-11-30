"use client";

import { useSession } from "@/features/auth/session-context";
import { MetricSeriesChart } from "@/features/metrics/metric-series-chart";
import type { HistoryMetric, HistorySubject } from "@/features/metrics/metric-series";
import { useIndicatorSeriesTimeline } from "@/features/metrics/use-indicator-series-timeline";
import { todayChinaIsoDate } from "@/lib/time";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type Point = OpenApiSchemas["MarketActivityRead"]["rows"][number];
const subject: HistorySubject = { scope: "market", symbol: "all", name: "全市场" };
const metrics: HistoryMetric[] = [
  { key: "amount", label: "成交额", unit: "amount", chart: "bar" },
  { key: "vr20", label: "20 日成交额比 VR20", unit: "number", unitLabel: "倍" },
];

export function MarketActivityChart({ days, rows }: { days: readonly string[]; rows: readonly Point[] }) {
  const { accessToken, user } = useSession();
  const timeline = useIndicatorSeriesTimeline(metrics.map((metric) => ({ subject, metric })),
    days.at(-1) ?? todayChinaIsoDate(), accessToken, user?.id);
  const plots = timeline.results.map(({ plot }, index) => {
    const points = new Map(plot.points);
    for (const row of rows) points.set(row.trade_date, index ? row.vr20 ?? null : row.amount_cny);
    return { ...plot, points: [...points].sort(([a], [b]) => a.localeCompare(b)) };
  });
  return <MetricSeriesChart label="成交额与 VR20 历史图" plots={plots} range={timeline.extent} history={timeline.history} compact />;
}
