"use client";

import { MetricSeriesChart } from "@/features/metrics/metric-series-chart";
import type { MetricPlotSeries } from "@/features/metrics/metric-series";
import type { RecoveryStudyDetail } from "@/lib/api/research-judgments";

import { recoveryPhaseLabel, recoveryTimelinePhases, type RecoveryTimelinePhase } from "./recovery-labels";

const colors = ["--chart-4", "--chart-3", "--chart-2", "--primary", "--danger", "--muted-foreground"];

export function RecoveryPhaseChart({ result, breadth = false, protection }: {
  result: RecoveryStudyDetail["result"];
  breadth?: boolean;
  protection?: MetricPlotSeries["points"];
}) {
  const rows = result.observations;
  const start = rows[0]?.day;
  const end = rows.at(-1)?.day;
  if (!start || !end) return null;
  const values = new Map(rows.map((row) => [row.day, row.close]));
  const points = result.episodes.flatMap((episode) => episode.timeline ?? []);
  const phases = (Object.keys(recoveryTimelinePhases) as RecoveryTimelinePhase[]).map((phase, index): MetricPlotSeries => ({
    id: phase, name: recoveryPhaseLabel(phase), chart: "points", unit: "index", color: colors[index],
    points: points.flatMap((point) => {
      const close = values.get(point.day);
      return point.phase === phase && close != null ? [[point.day, close]] : [];
    }),
  })).filter((plot) => plot.points.length > 0);
  const plots: MetricPlotSeries[] = [{ id: "close", name: "指数收盘", unit: "index", chart: "line", points: [...values] }, ...phases];
  if (protection?.length) plots.push({ id: "protection", name: "当日生效保护价", unit: "index", chart: "line", color: "--chart-3", points: protection });
  if (breadth && rows.some((row) => row.breadth20 != null || row.new_low20 != null)) plots.push(
    { id: "above20", name: "20 日均线广度", unit: "percent", chart: "line", color: "--chart-2", points: rows.map((row) => [row.day, row.breadth20]) },
    { id: "newlow20", name: "20 日创新低比例", unit: "percent", chart: "line", color: "--chart-4", points: rows.map((row) => [row.day, row.new_low20]) },
  );
  return <MetricSeriesChart label="指数收盘与修复阶段" range={{ start, end }} compact
    plots={plots} />;
}
