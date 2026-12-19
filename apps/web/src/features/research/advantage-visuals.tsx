"use client";

import { CardGrid } from "@/components/layout/page-layout";
import dynamic from "next/dynamic";

import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { ValueTrack } from "@/components/visualization/value-track";
import type { AdvantageReport } from "@/lib/api/advantage-research";
import { cn } from "@/lib/utils";

type Edge = NonNullable<AdvantageReport["edge"]>;
type Sample = "reference" | "validation";
type Bin = Edge["reference"]["histogram"][number];
const labels = { reference: "历史参照", validation: "样本外" } as const;
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const pct = (value: number | null | undefined) => value == null ? "—" : percent.format(value);
const binKey = (row: Bin) => JSON.stringify([row.lower, row.upper]);
export const edgeBinLabel = (bin: Bin) => bin.lower == null ? `低于 ${pct(bin.upper)}`
  : bin.upper == null ? `${pct(bin.lower)} 及以上` : `[${pct(bin.lower)}, ${pct(bin.upper)})`;

const ResearchChart = dynamic(() => import("@/features/metrics/metric-series-chart").then((module) => module.MetricSeriesChart), {
  ssr: false, loading: () => <div className="h-52"><LoadingState>正在打开研究图表…</LoadingState></div>,
});

export function ResearchTimePlot({ label, points, reference, percentage = false, bar = false }: {
  label: string;
  points: [string, number | null][];
  reference?: { value: number; label: string };
  percentage?: boolean;
  bar?: boolean;
}) {
  const present = points.some(([, value]) => value != null && Number.isFinite(value));
  if (!present) return null;
  const dates = points.map(([date]) => date).sort();
  return <ResearchChart label={label} range={{ start: dates[0], end: dates.at(-1)! }} reference={reference} compact
    plots={[{ id: label, name: label, chart: bar ? "bar" : "line", unit: percentage ? "percent" : "number",
      colorNegative: bar ? "--market-fall" : undefined, points }]} />;
}

export function EdgeComparison({ result, sample }: { result: Edge; sample: Sample }) {
  const samples = ["reference", "validation"] as const;
  const endpoints = samples.flatMap((key) => {
    const row = result[key];
    return [row.net_expectancy, row.clusters.confidence_lower, row.clusters.confidence_upper].flatMap((value) =>
      value != null && Number.isFinite(value) ? [Math.abs(value)] : []);
  });
  const scale = Math.max(0.0001, ...endpoints);
  const position = (value: number) => 50 + 50 * value / scale;
  const aligned = new Map(samples.flatMap((key) => result[key].histogram).map((bin) => [binKey(bin), bin]));
  const histograms = {
    reference: new Map(result.reference.histogram.map((bin) => [binKey(bin), bin.count])),
    validation: new Map(result.validation.histogram.map((bin) => [binKey(bin), bin.count])),
  };
  const share = (key: Sample, bin: string) => {
    const count = histograms[key].get(bin);
    return result[key].known_outcomes > 0 && count != null ? count / result[key].known_outcomes : null;
  };
  const bins = [...aligned.values()].sort((a, b) => (a.lower ?? -Infinity) - (b.lower ?? -Infinity));
  const maxShare = Math.max(0.01, ...bins.flatMap((bin) => samples.map((key) => share(key, binKey(bin)) ?? 0)));

  return <CardGrid aria-label="历史参照与样本外对照" layout="pair" align="start">
    <Card variant="flat">
      <CardContent layout="grid" spacing="compact">
        <div>
          <h4 className="text-sm font-semibold">净期望与 95% 置信区间</h4>
          <p className="text-xs text-muted-foreground">圆点为均值，横线为区间，中央竖线为零。</p>
        </div>
        <ul aria-label="两段样本的净期望" className="grid gap-3 divide-y divide-border/60">
          {samples.map((key) => {
            const row = result[key];
            const lower = row.clusters.confidence_lower;
            const upper = row.clusters.confidence_upper;
            const complete = lower != null && upper != null && lower <= upper;
            return <li key={key} className="grid gap-1 pt-1.5">
              <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
                <span className={cn("font-medium", key === sample && "text-primary")}>{labels[key]}</span>
                <strong className="tabular-nums">{pct(row.net_expectancy)}</strong>
              </div>
              <div className="relative h-6 rounded-sm bg-muted/55" aria-hidden="true">
                <div className="absolute inset-y-0 left-1/2 w-px bg-muted-foreground/70" />
                {complete ? <div className="absolute top-1/2 h-1 -translate-y-1/2 rounded-full"
                  style={{
                    left: `${position(lower)}%`, width: `${position(upper) - position(lower)}%`,
                    backgroundColor: key === sample ? "hsl(var(--primary))" : "hsl(var(--chart-2))",
                  }} /> : null}
                {row.net_expectancy != null ? <div className="absolute top-1/2 size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border border-card"
                  style={{ left: `${position(row.net_expectancy)}%`, backgroundColor: key === sample ? "hsl(var(--primary))" : "hsl(var(--chart-2))" }} /> : null}
              </div>
              <p className="text-xs tabular-nums text-muted-foreground">
                {complete ? `${pct(lower)} 至 ${pct(upper)}` : "置信区间待齐"} · {row.known_outcomes} / {row.matched} 个结果已知
              </p>
            </li>;
          })}
        </ul>
      </CardContent>
    </Card>
    <Card variant="flat">
      <CardContent layout="grid" spacing="tight">
        <div>
          <h4 className="text-sm font-semibold">净收益分布</h4>
          <p className="text-xs text-muted-foreground">组内占比以该研究区间的已知结果数为分母。</p>
        </div>
        {bins.length && samples.some((key) => result[key].known_outcomes > 0) ? <dl aria-label="各收益区间的样本占比" className="grid gap-1.5 divide-y divide-border/55">
          {bins.map((bin) => <div key={binKey(bin)} className="grid grid-cols-[minmax(5rem,1fr)_minmax(0,2fr)] items-center gap-2 py-1">
            <dt className="text-xs tabular-nums">{edgeBinLabel(bin)}</dt>
            <dd className="grid gap-1">
              {samples.map((key) => {
                const value = share(key, binKey(bin));
                return <div key={key} className="grid grid-cols-[minmax(3.5rem,auto)_minmax(1rem,1fr)_3.2rem] items-center gap-1 text-xs tabular-nums">
                  <span className={cn(key === sample ? "font-medium" : "text-muted-foreground")}>{labels[key]}</span>
                  <ValueTrack value={value} scale={maxShare} className={cn(key !== sample && "opacity-65")} />
                  <span className="text-right">{pct(value)}</span>
                </div>;
              })}
            </dd>
          </div>)}
        </dl> : <EmptyState title="暂无已知的分布结果" />}
      </CardContent>
    </Card>
  </CardGrid>;
}
