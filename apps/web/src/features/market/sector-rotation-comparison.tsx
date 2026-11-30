"use client";

import { Check, Plus, X } from "lucide-react";
import dynamic from "next/dynamic";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ValueTrack } from "@/components/visualization/value-track";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";
import type { MetricPlotSeries } from "@/features/metrics/metric-series";

import { formatMarketNumber, formatMarketPercent, marketTone } from "./market-monitor-client";

const HistoryChart = dynamic(() => import("@/features/metrics/metric-series-chart").then((module) => module.MetricSeriesChart), {
  ssr: false, loading: () => <div className="min-h-48"><LoadingState>正在绘制轮动历史…</LoadingState></div>,
});
type Group = OpenApiSchemas["SectorGroupRead"];
type Sector = OpenApiSchemas["SectorStructureRead"];
const metrics = { relative: "相对中证全指", absolute: "绝对收益", breadth: "站上 MA20 比例", breadthChange: "广度五日变化" } as const;
type Metric = keyof typeof metrics;
const historyMetrics = { relative: "相对收益（百分点）", absolute: "绝对收益（%）", rank: "组内排名" } as const;
type HistoryMetric = keyof typeof historyMetrics;
const maximumChoices = 4;
const rankCount = 10;
const ratio = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const title = (themes: boolean) => themes ? "题材" : "行业";
const rankText = (rank?: number | null) => rank == null ? "—" : `${rank}`;

function metricValue(row: Sector, key: Metric, period: string, day: string) {
  if (row.trade_date !== day) return null;
  if (key === "relative") return row.strengths[period]?.relative_return ?? null;
  if (key === "absolute") return row.strengths[period]?.absolute_return ?? null;
  if (key === "breadth") return row.internals?.above_ma20 ?? null;
  return row.internals?.above_ma20_change_5 ?? null;
}

function displayValue(value: number, key: Metric) {
  if (key === "relative" || key === "breadthChange") return `${formatMarketNumber(value * 100, true)} 个百分点`;
  return key === "breadth" ? ratio.format(value) : formatMarketPercent(value);
}

export function SectorRotationComparison({ group, period, tradeDate, rankDates, comparisonDates, reference, themes = false }: {
  group: Group;
  period: string;
  tradeDate: string;
  rankDates: readonly string[];
  comparisonDates: readonly string[];
  reference?: number | null;
  themes?: boolean;
}) {
  const id = useId();
  const [metric, setMetric] = useState<Metric>("relative");
  const [chosen, setChosen] = useState<string[]>();
  const [showHistory, setShowHistory] = useState(false);
  const [historyMetric, setHistoryMetric] = useState<HistoryMetric>("relative");
  const noun = title(themes);
  const sortValues = (key: Metric) => group.rows.flatMap((row) => {
    const value = metricValue(row, key, period, tradeDate);
    return value == null ? [] : [{ row, value }];
  }).sort((a, b) => b.value - a.value || a.row.symbol.localeCompare(b.row.symbol));
  const ranked = sortValues(metric);
  const relative = metric === "relative" ? ranked : sortValues("relative");
  const focus = relative.length ? relative : sortValues("absolute");
  const defaultSelection = [focus[0], focus[1], focus.length >= 4 ? focus.at(-1) : focus[2]]
    .flatMap((entry) => entry ? [entry.row.symbol] : []);
  const selected = (chosen ?? defaultSelection).filter((code) => group.rows.some((row) => row.symbol === code));
  const picked = selected.flatMap((code) => group.rows.filter((row) => row.symbol === code));
  const atLimit = selected.length >= maximumChoices;
  const toggle = (code: string) => setChosen(selected.includes(code)
    ? selected.filter((symbol) => symbol !== code) : atLimit ? selected : [...selected, code]);
  const scale = metric === "breadth" ? 1 : Math.max(0.0001, ...ranked.map(({ value }) => Math.abs(value)));
  const visible = ranked.length <= 8 ? ranked : [...ranked.slice(0, 4), ...ranked.slice(-4)];
  const observed = group.coverage?.[period];
  const fallback = metric === "absolute" ? ranked : sortValues("absolute");
  const eligible = observed?.observed ?? fallback.length;
  const advancing = observed?.positive ?? fallback.filter(({ value }) => value > 0).length;
  const expected = group.expected ?? group.rows.length;
  const retention = group.top_k_retention5;
  const top = relative[0];
  const pointsMetric = metric === "relative" || metric === "breadthChange";
  const dates = rankDates.slice(-rankCount);
  const tail = (row: Sector) => row.persistence.ranks.slice(-dates.length);
  const rotation = group.rows.filter((row) => {
    const ranks = tail(row);
    return selected.includes(row.symbol) || [ranks.at(-1), ranks.at(-6)].some((rank) => rank != null && rank <= group.top_k);
  }).sort((a, b) => (tail(a).at(-1) ?? Infinity) - (tail(b).at(-1) ?? Infinity)
    || (tail(a).at(-6) ?? Infinity) - (tail(b).at(-6) ?? Infinity) || a.symbol.localeCompare(b.symbol));
  const plots: MetricPlotSeries[] = showHistory ? picked.map((row) => ({
    id: row.symbol, name: row.name,
    unit: historyMetric === "rank" ? "rank" : historyMetric === "relative" ? "points" : "percent",
    chart: "line",
    bounds: historyMetric === "rank" ? [1, Math.max(2, expected)] : undefined,
    points: comparisonDates.map((day, index) => [day, historyMetric === "rank"
      ? row.comparison?.ranks[index] ?? null : row.comparison?.[historyMetric][period]?.[index] ?? null]),
  })) : [];
  const hasHistory = plots.some((plot) => plot.points.some(([, value]) => value != null));
  const selectedCoverage = plots.filter((plot) => plot.points.some(([, value]) => value != null)).length;

  return <section aria-label={`${noun}轮动对比`} className="grid min-w-0 gap-3 border-b border-border p-4">
    <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
      <h3 className="text-base font-semibold">{noun}轮动对比</h3>
      <p className="text-xs tabular-nums text-muted-foreground">{tradeDate} 收盘 · 中证全指近 {period} 日 {formatMarketPercent(reference ?? null)}</p>
    </div>
    <dl className="grid grid-cols-2 gap-3 border-y border-border py-3 lg:grid-cols-4">
      <SnapshotMetric label={`近 ${period} 日上涨`} value={eligible ? `${advancing} / ${eligible}` : "—"} hint={`有效${noun}中的上涨数`} />
      <SnapshotMetric label="收益覆盖" value={`${eligible} / ${expected}`} hint="同日有效 / 观察池" />
      <SnapshotMetric label={`前 ${group.top_k} 名五日留存`} value={retention == null ? "—" : ratio.format(retention)} hint="按 5 日收益排名" />
      <SnapshotMetric label={`近 ${period} 日超额居首`} value={top?.row.name ?? "—"}
        hint={top ? displayValue(top.value, "relative") : "等待同日基准数据"} />
    </dl>
    <div className="grid min-w-0 gap-3 xl:grid-cols-2">
      <Card variant="inset" className="min-w-0">
        <CardHeader className="flex-row flex-wrap items-start justify-between gap-2 p-3">
          <div><CardTitle asChild className="text-sm"><h4>板块强弱</h4></CardTitle>
            <CardDescription>{visible.length < ranked.length ? "显示两端各 4 个板块" : "按所选指标排序"}{pointsMetric ? " · 单位为百分点" : ""}</CardDescription></div>
          <Field orientation="horizontal" className="w-auto gap-2">
            <FieldLabel htmlFor={`${id}-metric`} className="shrink-0 whitespace-nowrap">指标</FieldLabel>
            <Select value={metric} onValueChange={(value) => setMetric(value as Metric)}>
              <SelectTrigger id={`${id}-metric`} className="h-8"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>{Object.entries(metrics).map(([key, label]) =>
                <SelectItem key={key} value={key}>{label}</SelectItem>)}</SelectGroup></SelectContent>
            </Select>
          </Field>
        </CardHeader>
        <CardContent className="grid gap-1 px-3 pb-3">
          {!visible.length ? <EmptyState title="当前截面缺少有效读数" /> : null}
          {visible.length ? <ol aria-label={`按${metrics[metric]}比较`} className="grid gap-1">
            {visible.map(({ row, value }) => {
              const included = selected.includes(row.symbol);
              return <li key={row.symbol}>
                <Button type="button" variant="ghost" size="sm" className="grid h-auto w-full grid-cols-[minmax(4.3rem,0.85fr)_minmax(2.4rem,1fr)_auto] justify-normal gap-2 px-1.5 py-1.5 text-left"
                  aria-label={`${included ? "移出" : "加入"}${row.name}对比，${metrics[metric]}${displayValue(value, metric)}`} aria-pressed={included}
                  disabled={atLimit && !included} onClick={() => toggle(row.symbol)}>
                  <span className="flex min-w-0 items-center gap-1"><span className="break-words whitespace-normal leading-tight">{row.name}</span>
                    {included ? <Check className="shrink-0 text-primary" aria-hidden="true" /> : null}</span>
                  <ValueTrack value={value} scale={scale} signed={metric !== "breadth"} className="h-2.5" />
                  <span className={cn("whitespace-nowrap text-right text-xs tabular-nums", metric !== "breadth" && marketTone(value))}>
                    {pointsMetric ? formatMarketNumber(value * 100, true) : displayValue(value, metric)}
                  </span>
                </Button>
              </li>;
            })}
          </ol> : null}
        </CardContent>
      </Card>
      <Card variant="inset" className="min-w-0">
        <CardHeader className="p-3"><CardTitle asChild className="text-sm"><h4>领先席位变动</h4></CardTitle>
          <CardDescription>列出当前或 5 日前进入组内前 {group.top_k} 名的板块，以及已选板块。</CardDescription></CardHeader>
        <CardContent className="grid gap-2 px-0 pb-3">
          {dates.length && rotation.length ? <Table scrollLabel="横向浏览近期排名" aria-label={`${noun}近期名次矩阵`}
            className="min-w-[27rem] [&_th]:h-8 [&_th]:px-1 [&_td]:px-1 [&_td]:py-1">
            <TableHeader><TableRow>
              <TableHead scope="col" className="sticky left-0 z-[1] min-w-20 bg-card pl-3">{noun}</TableHead>
              {dates.map((day) => <TableHead scope="col" key={day} className="min-w-9 whitespace-nowrap text-center text-xs"><time dateTime={day} title={day}>{day.slice(5)}</time></TableHead>)}
              <TableHead scope="col" className="min-w-12 whitespace-nowrap text-center text-xs">五日变动</TableHead>
            </TableRow></TableHeader>
            <TableBody>{rotation.map((row) => <TableRow key={row.symbol}>
              <TableHead scope="row" className="sticky left-0 z-[1] bg-card font-medium">
                <Button type="button" size="sm" variant="ghost" className="h-7 w-full justify-start px-1.5"
                  aria-label={`${selected.includes(row.symbol) ? "移出" : "加入"}${row.name}历史对比`} aria-pressed={selected.includes(row.symbol)}
                  disabled={atLimit && !selected.includes(row.symbol)} onClick={() => toggle(row.symbol)}>
                  <span className="truncate" title={row.name}>{row.name}</span>
                </Button>
              </TableHead>
              {dates.map((day, index) => {
                const rank = tail(row)[index];
                return <TableCell key={day} aria-label={`${day} ${rank == null ? "名次缺失" : `第 ${rank} 名`}`} className="text-center text-xs tabular-nums">
                  <span className={cn("inline-flex min-w-5 justify-center rounded px-0.5 py-0.5", rank != null && rank <= group.top_k
                    ? "bg-primary/15 font-semibold text-primary" : "text-muted-foreground")}>{rankText(rank)}</span>
                </TableCell>;
              })}
              <TableCell className="whitespace-nowrap text-center text-xs tabular-nums"><RankChange value={row.comparison?.rank_change5} /></TableCell>
            </TableRow>)}</TableBody>
          </Table> : <div className="px-3"><EmptyState title="暂无可对比的席位" /></div>}
          <p className="px-3 text-xs text-muted-foreground">按滚动 5 日收益排名。蓝色为前 {group.top_k} 名，缺少完整排名时留空。</p>
        </CardContent>
      </Card>
    </div>
    <Card variant="inset" className="min-w-0">
      <CardHeader className="flex-row flex-wrap items-start justify-between gap-2 p-3">
        <div><CardTitle asChild className="text-sm"><h4>同图追踪</h4></CardTitle>
          <CardDescription>最多比较 {maximumChoices} 个{noun}的累计收益、超额收益或名次。</CardDescription></div>
        <Button type="button" size="sm" variant="outline" aria-expanded={showHistory} aria-controls={`${id}-history`}
          onClick={() => setShowHistory(!showHistory)}>{showHistory ? "收起历史对比" : "展开历史对比"}</Button>
      </CardHeader>
      <CardContent className={cn("min-w-0 gap-3 px-3 pb-3", showHistory ? "grid" : "hidden")} id={`${id}-history`}>
        {showHistory ? <>
          <div className="flex min-w-0 flex-wrap items-center gap-2" role="group" aria-label="已选比较板块">
            {picked.map((row) => <Button key={row.symbol} type="button" size="sm" variant="secondary" className="min-w-0 max-w-full"
              aria-label={`移除${row.name}对比`} onClick={() => toggle(row.symbol)}><span className="truncate">{row.name}</span><X aria-hidden="true" /></Button>)}
          </div>
          <div className="flex flex-wrap gap-2">
            <Field orientation="horizontal" className="w-auto gap-2">
              <FieldLabel htmlFor={`${id}-add`} className="shrink-0 whitespace-nowrap">添加{noun}</FieldLabel>
              <Select value="" disabled={atLimit || selected.length === group.rows.length} onValueChange={(code) => toggle(code)}>
                <SelectTrigger id={`${id}-add`} className="h-8"><Plus aria-hidden="true" /><SelectValue placeholder={`选择${noun}`} /></SelectTrigger>
                <SelectContent><SelectGroup>{group.rows.filter((row) => !selected.includes(row.symbol)).map((row) =>
                  <SelectItem key={row.symbol} value={row.symbol}>{row.name}</SelectItem>)}</SelectGroup></SelectContent>
              </Select>
            </Field>
            <Field orientation="horizontal" className="w-auto gap-2">
              <FieldLabel htmlFor={`${id}-history-metric`} className="shrink-0 whitespace-nowrap">历史指标</FieldLabel>
              <Select value={historyMetric} onValueChange={(value) => setHistoryMetric(value as HistoryMetric)}>
                <SelectTrigger id={`${id}-history-metric`} className="h-8"><SelectValue /></SelectTrigger>
                <SelectContent><SelectGroup>{Object.entries(historyMetrics).map(([key, label]) =>
                  <SelectItem key={key} value={key}>{label}</SelectItem>)}</SelectGroup></SelectContent>
              </Select>
            </Field>
          </div>
          {hasHistory ? <>
            <p className="text-xs text-muted-foreground">{historyMetric === "rank" ? "按 5 日收益排名，第 1 名在上方" : `按同一截止日比较滚动 ${period} 日收益`} · 有效序列 {selectedCoverage} / {selected.length}</p>
            <HistoryChart label={`${noun}${historyMetrics[historyMetric]}历史对比`} range={{ start: comparisonDates[0], end: comparisonDates.at(-1)! }}
              plots={plots} reference={historyMetric === "rank" ? undefined : { value: 0, label: "零线" }} compact />
          </> : <EmptyState title={selected.length ? "所选板块暂无该指标历史" : `请选择要比较的${noun}`}>
            {selected.length ? "最新截面和已取得的名次仍可在上方查看。" : null}
          </EmptyState>}
        </> : null}
      </CardContent>
    </Card>
  </section>;
}

function SnapshotMetric({ label, value, hint }: { label: string; value: string; hint: string }) {
  return <div className="min-w-0 px-1">
    <dt className="text-xs text-muted-foreground">{label}</dt>
    <dd className="break-words text-base font-semibold tabular-nums">{value}</dd>
    <dd className="text-xs text-muted-foreground">{hint}</dd>
  </div>;
}

function RankChange({ value }: { value?: number | null }) {
  if (value == null) return <span className="text-muted-foreground">—</span>;
  if (!value) return <span className="text-muted-foreground">持平</span>;
  return <span className={marketTone(value)}>{value > 0 ? "升" : "降"} {Math.abs(value)}</span>;
}
