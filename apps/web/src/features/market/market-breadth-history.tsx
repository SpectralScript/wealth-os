"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import dynamic from "next/dynamic";
import { useId, useMemo, useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { TableCell, TableRow } from "@/components/ui/table";
import { DataTable } from "@/components/ui/data-table";
import { useSession } from "@/features/auth/session-context";
import type { HistoryMetric, HistorySubject } from "@/features/metrics/metric-series";
import { useIndicatorSeriesTimeline } from "@/features/metrics/use-indicator-series-timeline";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import type { BreadthChartLine } from "./market-breadth-chart";
import {
  formatMarketNumber, formatMarketPercent, readMarketBreadthHistory, type BreadthBenchmarkSymbol,
} from "./market-monitor-client";

const BreadthChart = dynamic(
  () => import("@/features/metrics/metric-series-chart").then((module) => module.MetricSeriesChart),
  { ssr: false, loading: () => <div className="p-4"><LoadingState>正在打开广度图表…</LoadingState></div> },
);
const benchmarks: Record<BreadthBenchmarkSymbol, string> = { "000985.CSI": "中证全指", "000300.SH": "沪深 300" };
const views = { advance: "涨跌分布", averages: "均线广度", extremes: "新高新低" } as const;
type View = keyof typeof views;
type History = OpenApiSchemas["MarketBreadthHistoryRead"];
type BreadthPoint = OpenApiSchemas["MarketBreadthPointRead"];
type Observation = OpenApiSchemas["BreadthExtremesChangeRead"]["observations"][number];
const observationLabels: Record<Observation, string> = {
  advance_narrowing: "指数上涨，新高家数减少",
  decline_narrowing: "指数创新低，新低家数减少",
  polarization: "新高与新低家数同时增加",
};
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 0, signDisplay: "exceptZero" });
const movingAverages = [
  { period: 5, color: "--chart-3" }, { period: 20, color: "--primary" },
  { period: 60, color: "--chart-2" }, { period: 120, color: "--chart-4" },
] as const;

export function MarketBreadthHistory({ overviewDate }: { overviewDate: string }) {
  const { accessToken, user } = useSession();
  const id = useId();
  const [view, setView] = useState<View>("averages");
  const [window, setWindow] = useState("20");
  const [symbol, setSymbol] = useState<BreadthBenchmarkSymbol>("000985.CSI");
  const [date, setDate] = useState<string>();
  const query = useQuery({
    queryKey: ["market-breadth-history", user?.id, symbol, overviewDate],
    queryFn: ({ signal }) => readMarketBreadthHistory(accessToken!, symbol, signal),
    enabled: !!accessToken, staleTime: 60_000, retry: false,
    refetchInterval: (query) => query.state.data?.status === "loading" ? 3_000 : false,
  });
  const chart = useMemo(() => buildChart(query.data, view, window, symbol), [query.data, view, window, symbol]);
  const market: HistorySubject = { scope: "market", symbol: "all", name: "全市场" };
  const reference: HistorySubject = { scope: "price", symbol, name: benchmarks[symbol], kind: "index" };
  const keys = view === "advance" ? ["advance", "advance5"] : view === "averages"
    ? [...movingAverages.map(({ period }) => `breadth${period}`), "breadthChange5"]
    : [`newHighRatio${window}`, `newLowRatio${window}`, `newExtremeBalance${window}`];
  const benchmarkMetric: HistoryMetric = { key: "close", label: benchmarks[symbol], unit: "index" };
  const series = chart.lines.map((line, index) => ({
    subject: market, metric: { key: keys[index], label: line.name,
      unit: line.unit === "%" ? "percent" : "points", chart: line.type ?? "line" } satisfies HistoryMetric,
  }));
  const timeline = useIndicatorSeriesTimeline([{ subject: reference, metric: benchmarkMetric }, ...series],
    chart.dates.at(-1) ?? overviewDate, accessToken, user?.id);
  const lineValues = timeline.results.map(({ plot }, index) => {
    const line = index ? chart.lines[index - 1] : chart.benchmark;
    const values = new Map(plot.points);
    chart.dates.forEach((day, i) => {
      const value = line.values[i];
      if (value != null) values.set(day, index ? value / 100 : value);
    });
    return values;
  });
  const plots = timeline.results.map(({ plot }, index) => ({
    ...plot, color: index ? chart.lines[index - 1].color : "--primary",
    points: [...lineValues[index]].sort(([a], [b]) => a.localeCompare(b)),
    bounds: index && view !== "extremes" && plot.unit === "percent" ? [0, 1] as [number, number] : undefined,
  })).filter((plot, index) => index || plot.points.some(([, value]) => value != null));
  const dates = [...new Set([...chart.dates, ...lineValues.flatMap((values) => [...values.keys()])])].sort();
  const picked = date && dates.includes(date) ? date : chart.latest ?? dates.at(-1);
  const index = picked ? dates.indexOf(picked) : -1;
  const recordedExtremes = picked ? chart.extremes[chart.dates.indexOf(picked)] : undefined;
  const marketRecord = timeline.results[1]?.points.find((row) => row.date === picked);
  const highCount = recordedExtremes?.high_count ?? marketRecord?.values[`newHighCount${window}`];
  const lowCount = recordedExtremes?.low_count ?? marketRecord?.values[`newLowCount${window}`];
  const pending = query.isPending || query.data?.status === "loading";
  const incomplete = query.data?.status === "incomplete";
  const benchmarkAvailable = [...lineValues[0].values()].some((value) => value != null);

  return <Card className="min-w-0">
    <CardHeader className="gap-3 px-4 py-3">
      <CardTitle asChild className="text-sm"><h3>历史走势与背离</h3></CardTitle>
      <div className="flex flex-wrap justify-between gap-3">
        <div role="group" aria-label="广度指标" className="flex flex-wrap items-center gap-1">
          {(Object.entries(views) as [View, string][]).map(([key, label]) => (
            <Button key={key} type="button" size="sm" variant={view === key ? "secondary" : "ghost"}
              aria-pressed={view === key} onClick={() => setView(key)}>{label}</Button>
          ))}
        </div>
        <FieldGroup className="w-auto flex-row flex-wrap gap-3">
          <Field orientation="horizontal" className="w-auto gap-2">
            <FieldLabel htmlFor={`${id}-benchmark`} className="shrink-0">对照基准</FieldLabel>
            <Select value={symbol} onValueChange={(value: BreadthBenchmarkSymbol) => setSymbol(value)}>
              <SelectTrigger id={`${id}-benchmark`} className="h-8 w-auto"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>
                {(Object.entries(benchmarks)).map(([key, label]) => <SelectItem key={key} value={key}>{label}</SelectItem>)}
              </SelectGroup></SelectContent>
            </Select>
          </Field>
        </FieldGroup>
      </div>
    </CardHeader>
    {!dates.length && (pending || !timeline.history.hasMore) ? <CardContent className="px-4 pb-4">
      {pending ? <LoadingState>正在读取市场广度历史…</LoadingState> :
        <EmptyState title="暂无可用的市场广度历史"
          action={<Button variant="outline" size="sm" onClick={() => void query.refetch()}>重试</Button>} />}
    </CardContent> : <>
      {pending || incomplete || query.isError || !benchmarkAvailable ? <p className="px-4 text-xs text-muted-foreground" role="status">
        {pending ? "部分交易日仍在核验，缺口保留。" : incomplete || query.isError ?
          "部分交易日尚未核齐，显示已有数据。" : "所选基准暂无可对齐行情。"}
      </p> : null}
      <BreadthChart label="市场广度与基准联动图" plots={plots} range={timeline.extent} history={timeline.history} onDate={setDate} compact />
      {picked ? <div className="grid gap-2 border-y border-border px-4 py-3">
        <InlineGroup>
          <time dateTime={picked} className="text-sm font-medium tabular-nums">{picked}</time>
          <Button type="button" size="icon" variant="ghost" aria-label="前一交易日" className="size-7"
            disabled={index <= 0} onClick={() => setDate(dates[index - 1])}><ChevronLeft aria-hidden="true" /></Button>
          <Button type="button" size="icon" variant="ghost" aria-label="后一交易日" className="size-7"
            disabled={index >= dates.length - 1} onClick={() => setDate(dates[index + 1])}><ChevronRight aria-hidden="true" /></Button>
        </InlineGroup>
        <dl aria-label="所选交易日广度" className="flex flex-wrap gap-x-5 gap-y-2 text-xs tabular-nums">
          <div><dt className="text-muted-foreground">{benchmarks[symbol]}收盘</dt>
            <dd className="mt-1 font-medium">{formatMarketNumber(lineValues[0].get(picked) ?? null)}</dd>
          </div>
          {chart.lines.map((line, lineIndex) => {
            const value = lineValues[lineIndex + 1].get(picked);
            return <div key={line.name}><dt className="text-muted-foreground">{line.name}</dt>
              <dd className="mt-1 font-medium">{value == null ? "—" : line.unit === "%" ?
                percent.format(value) : `${formatMarketNumber(value * 100, true)} 个百分点`}</dd>
            </div>;
          })}
          {view === "extremes" ? <div>
            <dt className="text-muted-foreground">新高／新低家数</dt>
            <dd className="mt-1 font-medium">{highCount != null && lowCount != null ? `${highCount}／${lowCount}` : "—"}</dd>
          </div> : null}
        </dl>
      </div> : null}
      <CardContent className="grid min-w-0 gap-2 px-4 pb-4 pt-3 sm:px-4">
        <InlineGroup justify="between">
          <h4 className="text-sm font-medium">广度观察</h4>
          <FieldGroup className="w-auto">
            <Field orientation="horizontal" className="w-auto gap-2">
              <FieldLabel htmlFor={`${id}-window`} className="shrink-0">新高新低窗口</FieldLabel>
              <Select value={window} onValueChange={setWindow}>
                <SelectTrigger id={`${id}-window`} className="h-8 w-auto"><SelectValue /></SelectTrigger>
                <SelectContent><SelectGroup>
                  <SelectItem value="20">20 日</SelectItem><SelectItem value="60">60 日</SelectItem>
                </SelectGroup></SelectContent>
              </Select>
            </Field>
          </FieldGroup>
        </InlineGroup>
        {chart.events.length ? <div className="min-w-0 [&>div]:max-h-64"><DataTable aria-label="市场广度背离与分化记录" rows={chart.events} pageSize={10} initialSort={{ column: 0, direction: "descending" }} resetKey={`${symbol}:${window}`}
          columns={[
            { label: "交易日", value: r => r.day },
            { label: "观察", value: r => r.change.observations.map(name => observationLabels[name]).join("、") },
            { label: "指数涨跌", value: r => r.ratio, className: "text-right" },
            { label: "新高家数变动", value: r => r.change.high_change, className: "text-right" },
            { label: "新低家数变动", value: r => r.change.low_change, className: "text-right" },
          ]}>
          {(shown) => shown.map(({ day, ratio, change }) => (
              <TableRow key={day} className="tabular-nums">
                <TableCell className="py-1"><Button variant="link" className="h-auto p-0" size="sm"
                  onClick={() => setDate(day)}>{day}</Button></TableCell>
                <TableCell>{change.observations.map((name) => observationLabels[name]).join("、")}</TableCell>
                <TableCell className="text-right">{formatMarketPercent(ratio)}</TableCell>
                <TableCell className="text-right">{number.format(change.high_change)}</TableCell>
                <TableCell className="text-right">{number.format(change.low_change)}</TableCell>
              </TableRow>
            ))}
        </DataTable></div> : <p className="py-1 text-sm text-muted-foreground">所选区间暂无符合条件的观察记录。</p>}
        <p className="text-xs leading-relaxed text-muted-foreground">
          家数变动与前一交易日相比。指数新低按收盘价与此前同窗口比较。背离作为观察提示。
        </p>
      </CardContent>
    </>}
  </Card>;
}

export function MarketBreadthTrend({ day, period, recent }: {
  day: string; period: 20 | 60; recent: { date: string; ratio: number | null }[];
}) {
  const { accessToken, user } = useSession();
  const [active, setActive] = useState<string>();
  const timeline = useIndicatorSeriesTimeline([{
    subject: { scope: "market", symbol: "all", name: "全市场" },
    metric: { key: `breadth${period}`, label: `${period} 日均线广度 B${period}`, unit: "percent" },
  }], day, accessToken, user?.id);
  const [{ plot }] = timeline.results;
  const points = new Map(plot.points);
  for (const row of recent) if (row.ratio != null || !points.has(row.date)) points.set(row.date, row.ratio);
  const dates = [...points.keys()].sort();
  const picked = active && points.has(active) ? active : dates.at(-1);
  return <>
    <BreadthChart label={plot.name} plots={[{ ...plot, points: dates.map((date) => [date, points.get(date) ?? null]),
      bounds: [0, 1] }]} range={timeline.extent} history={timeline.history} onDate={setActive} compact />
    {picked ? <p className="text-xs tabular-nums text-muted-foreground">
      {picked} · 站上 {period} 日均线 {formatMarketPercent(points.get(picked) ?? null)}
    </p> : null}
  </>;
}

function buildChart(data: History | undefined, view: View, window: string, symbol: BreadthBenchmarkSymbol) {
  const dates = data?.trading_days ?? [];
  const visible = new Set(dates);
  const breadthRows = new Map((data?.rows ?? []).map((row) => [row.trade_date, row]));
  const benchmarkRows = new Map((data?.benchmark ?? []).map((row) => [row.trade_date, row]));
  const benchmark = { name: benchmarks[symbol], values: dates.map((day) => benchmarkRows.get(day)?.close ?? null) };
  const line = (
    name: string, color: BreadthChartLine["color"], value: (row: BreadthPoint) => number | null | undefined,
    unit: BreadthChartLine["unit"] = "%", type?: BreadthChartLine["type"],
  ): BreadthChartLine => ({
    name, color, unit, type, values: dates.map((day) => {
      const point = breadthRows.get(day);
      const result = point ? value(point) : null;
      return result == null ? null : result * 100;
    }),
  });
  const lines = view === "advance" ? [
    line("AR", "--primary", (row) => row.advance_ratio), line("AR5", "--chart-2", (row) => row.advance_ratio_5),
  ] : view === "averages" ? [
    ...movingAverages.map(({ period, color }) => line(`B${period}`, color, (row) => row.above_ma[period]?.ratio)),
    line("B20 五日变动", "--chart-5", (row) => row.breadth_change_20_5, "百分点", "bar"),
  ] : [
    line("新高占比", "--market-rise", (row) => row.extremes[window]?.high_ratio),
    line("新低占比", "--market-fall", (row) => row.extremes[window]?.low_ratio),
    line("新高减新低", "--chart-5", (row) => row.extremes[window]?.balance, "百分点", "bar"),
  ];
  const events = [...(data?.benchmark ?? [])].reverse().flatMap((row) => {
    const change = row.changes[window];
    return visible.has(row.trade_date) && change?.observations.length ?
      [{ day: row.trade_date, ratio: row.return_ratio, change }] : [];
  });
  return {
    dates, benchmark, lines, events, latest: dates.filter((day) => breadthRows.has(day)).at(-1) ?? dates.at(-1),
    extremes: dates.map((day) => breadthRows.get(day)?.extremes[window]),
  };
}
