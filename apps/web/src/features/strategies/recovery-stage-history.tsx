"use client";

import { useMemo, useState } from "react";

import { DataTable } from "@/components/ui/data-table";
import { TableCell, TableRow } from "@/components/ui/table";
import { MetricSeriesChart, type MetricChartBand } from "@/features/metrics/metric-series-chart";
import type { ChartDateRange } from "@/features/metrics/chart-date-range";
import type { IndicatorHistoryControls } from "@/features/metrics/indicator-timeline";
import type { HistoryPoint, HistorySubject, MetricPlotSeries, MetricSeries } from "@/features/metrics/metric-series";
import { useIndicatorSeriesTimeline } from "@/features/metrics/use-indicator-series-timeline";
import { recoveryPhaseLabel, recoveryTimelinePhases } from "@/features/research/recovery-labels";

type Phase = NonNullable<HistoryPoint["recovery_phase"]>;
type PhasePeriod = ChartDateRange & { phase: Phase; sessions: number };

const phaseStyles = {
  PH0: { color: "--chart-4", swatch: "bg-chart-4/35" },
  PH1: { color: "--chart-3", swatch: "bg-chart-3/35" },
  PH2: { color: "--primary", swatch: "bg-primary/35" },
  PH3: { color: "--chart-2", swatch: "bg-chart-2/35" },
  FAIL: { color: "--danger", swatch: "bg-danger/35" },
  END: { color: "--muted-foreground", swatch: "bg-muted-foreground/35" },
  none: { color: "--muted", swatch: "bg-muted" },
  unknown: { color: "--border", swatch: "bg-border" },
} satisfies Record<Phase, { color: string; swatch: string }>;

function phaseLabel(phase: Phase) {
  if (phase === "none") return "无进行中的修复事件";
  if (phase === "unknown") return "阶段待核验";
  return recoveryPhaseLabel(phase);
}

function groupPeriods(rows: readonly HistoryPoint[]) {
  const periods: PhasePeriod[] = [];
  for (const row of rows) {
    const phase = row.recovery_phase ?? "unknown";
    const previous = periods.at(-1);
    if (previous?.phase === phase) {
      previous.end = row.date;
      previous.sessions++;
    } else {
      periods.push({ start: row.date, end: row.date, phase, sessions: 1 });
    }
  }
  return periods;
}

export function RecoveryStageHistory({ subject, end, token, owner }: {
  subject: HistorySubject; end: string; token: string; owner: string;
}) {
  const items = useMemo<MetricSeries[]>(() => [
    { subject, metric: { key: "close", label: "指数收盘", unit: "index" } },
    { subject, metric: { key: "breadth", label: "20 日均线广度", unit: "percent" } },
    { subject, metric: { key: "newLow", label: "20 日创新低比例", unit: "percent" } },
  ], [subject]);
  const { results, extent, history } = useIndicatorSeriesTimeline(items, end, token, owner);
  const rows = results[0].points.filter((row) => row.date >= extent.start && row.date <= extent.end);
  const periods = groupPeriods(rows);
  const bands: MetricChartBand[] = periods.map(({ start, end, phase, sessions }) => ({
    start, end, color: phaseStyles[phase].color,
    label: sessions >= 5 && phase !== "none" && phase !== "unknown" ? recoveryTimelinePhases[phase] : undefined,
  }));
  const plots = results.flatMap(({ plot, item, validPoints }, index) =>
    index !== 0 && !validPoints.length ? [] : [{
      ...plot, name: item.metric.label, color: [undefined, "--chart-2", "--chart-4"][index],
    }]);
  return <>
    <RecoveryHistoryPlot plots={plots} extent={extent} bands={bands} history={history} rows={rows} />
    {periods.length ? <details className="min-w-0">
      <summary className="cursor-pointer text-sm font-medium">查看各阶段起止日期</summary>
      <DataTable aria-label="各阶段起止日期" rows={[...periods].reverse()} pageSize={8}
        columns={[{ label: "起始日" }, { label: "结束日" }, { label: "阶段" }]}>
        {(window) => window.map((period) => <TableRow key={period.start}>
          <TableCell className="whitespace-nowrap tabular-nums">{period.start}</TableCell>
          <TableCell className="whitespace-nowrap tabular-nums">{period.end}</TableCell>
          <TableCell>{phaseLabel(period.phase)}</TableCell>
        </TableRow>)}
      </DataTable>
    </details> : null}
  </>;
}

function RecoveryHistoryPlot({ plots, extent, bands, history, rows }: {
  plots: MetricPlotSeries[]; extent: ChartDateRange; bands: MetricChartBand[];
  history: IndicatorHistoryControls; rows: readonly HistoryPoint[];
}) {
  const [hoverDay, setHoverDay] = useState<string>();
  const selected = (hoverDay ? rows.find(({ date }) => date === hoverDay) : undefined) ?? rows.at(-1);
  const visiblePhases = new Set(rows.map((row) => row.recovery_phase ?? "unknown"));
  return <>
    {visiblePhases.size ? <ul aria-label="阶段色带图例" className="flex flex-wrap gap-x-4 gap-y-1.5 text-xs">
      {(Object.keys(phaseStyles) as Phase[]).filter((phase) => visiblePhases.has(phase)).map((phase) => <li key={phase}
        className="inline-flex items-center gap-1.5 whitespace-nowrap">
        <span className={`size-2.5 rounded-sm ${phaseStyles[phase].swatch}`} aria-hidden="true" />{phaseLabel(phase)}
      </li>)}
    </ul> : null}
    {selected ? <p className="flex flex-wrap items-baseline gap-x-2 text-xs text-muted-foreground" aria-label="走势日期阶段">
      <span className="whitespace-nowrap tabular-nums">{selected.date}</span>
      <span className="font-medium text-foreground">{phaseLabel(selected.recovery_phase ?? "unknown")}</span>
    </p> : null}
    <MetricSeriesChart label="指数收盘与修复阶段" range={extent} plots={plots} bands={bands}
      history={history} onDate={setHoverDay} compact />
  </>;
}
