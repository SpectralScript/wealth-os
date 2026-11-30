"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useId, useState, type ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { TableCell, TableHead, TableRow } from "@/components/ui/table";
import { DataTable } from "@/components/ui/data-table";
import { MetricHistoryButton } from "@/features/metrics/metric-history";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { formatMarketPercent, marketTone } from "./market-monitor-client";

const SentimentChart = dynamic(
  () => import("./market-sentiment-chart").then((module) => module.MarketSentimentChart),
  { ssr: false, loading: () => <LoadingState>正在打开情绪历史…</LoadingState> },
);
type Snapshot = OpenApiSchemas["MarketSentimentRead"];
type Mood = OpenApiSchemas["MarketSentimentPointRead"];
type Counts = OpenApiSchemas["SentimentCountsRead"];
type Phase = OpenApiSchemas["SentimentPhaseRead"];
const bands = {
  all: "全 A 有效样本", "5": "5% 限幅", "10": "10% 限幅", "20": "20% 限幅", "30": "30% 限幅", st: "风险警示",
};
const phases: Record<Phase["state"], { label: string; posture: string }> = {
  ice: { label: "冰点", posture: "观察" },
  repair: { label: "修复", posture: "观察修复持续性" },
  ferment: { label: "发酵", posture: "研究情绪动量" },
  climax: { label: "高潮", posture: "加强风险复核" },
  divergence: { label: "分歧", posture: "检查修复或退潮" },
  retreat: { label: "退潮", posture: "超短研究信号进入复核" },
  mixed: { label: "未见明确阶段", posture: "观察" },
};
const evidenceLabels: Record<string, string> = {
  promotion_down: "晋级率下降", premium_loss_widening: "接力亏损扩大", limit_down_rising: "跌停增加",
  limit_down_high: "跌停家数处于近 20 日高位", limit_up_low: "涨停家数处于近 20 日低位",
  premium_negative: "昨日涨停溢价为负", touch_high: "触板率处于近 20 日高位",
  limit_up_high: "涨停家数处于近 20 日高位", height_rising: "连板高度提升",
  failure_high: "炸板率处于近 20 日高位", failure_rising: "炸板率上升", promotion_up: "晋级率上升",
  premium_improving: "接力溢价改善", limit_up_rising: "涨停增加", limit_down_falling: "跌停减少",
  strong_improving: "昨日强势股收益改善",
};
const count = new Intl.NumberFormat("zh-CN");
const fraction = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const ratio = (value?: number | null) => value == null ? "—" : fraction.format(value);
const premium = (value?: number | null) => formatMarketPercent(value ?? null);
const size = (value?: number | null) => value == null ? "—" : count.format(value);
type MoodMetric = { key: string; label: string; unit: "count" | "percent" };
type RenderMetric = (metric: MoodMetric, value: string, comparison?: MoodMetric) => ReactNode;

export function MarketSentimentPanel({ data, pending, error, retry, renderMetric }: {
  data?: Snapshot; pending: boolean; error: boolean; retry: () => void;
  renderMetric?: (sample: string, ...args: Parameters<RenderMetric>) => ReactNode;
}) {
  const id = useId();
  const [group, setGroup] = useState("all");
  const [history, setHistory] = useState(false);
  const latest = data?.rows.at(-1);
  const selected = group === "st" && latest?.groups.st == null ? "all" : group;
  const counts = latest?.groups[selected];
  const loading = pending || data?.status === "loading";
  const render: RenderMetric = (metric, value, comparison) => renderMetric ? renderMetric(selected, metric, value, comparison)
    : <MetricHistoryButton subject={{ scope: "sentiment", symbol: selected, name: "A 股市场情绪" }}
      metric={metric} comparison={comparison}>{value}</MetricHistoryButton>;
  return <section aria-labelledby="market-sentiment-title" className="grid min-w-0 grid-cols-1 gap-3">
    <header className="flex flex-wrap items-baseline justify-between gap-2">
      <h2 id="market-sentiment-title" className="scroll-mt-24 text-base font-semibold">市场情绪与赚钱效应</h2>
      {latest ? <p className="text-xs text-muted-foreground">{latest.trade_date} 收盘 · 沪深北 A 股 · TuShare</p> : null}
    </header>
    {!latest ? <Card><CardContent className="p-4">
      {loading ? <LoadingState>正在核验日线与涨跌停价…</LoadingState> :
        data?.status === "unconfigured" ? <EmptyState title="TuShare 数据源尚未启用"
          action={<Button variant="outline" size="sm" asChild><Link href="/data/sources">查看数据源</Link></Button>} /> :
          <EmptyState title="暂无已核验的情绪行情"
            action={<Button variant="outline" size="sm" onClick={retry}>重试</Button>} />}
    </CardContent></Card> : <>
      {loading || error || data?.status === "incomplete" ? <p role="status" className="text-xs text-muted-foreground">
        {error ? "情绪行情更新失败，显示上次结果。" :
          loading ? "正在补齐情绪历史，先显示已核验数据。" : "部分交易日尚未核齐，显示已有数据。"}
      </p> : null}
      <Card>
        <CardContent className="grid gap-3 px-4 py-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center">
          <PhaseSummary phase={latest.phase} />
          <FieldGroup className="w-auto">
            <Field orientation="horizontal" className="w-auto gap-2">
              <FieldLabel htmlFor={`${id}-band`} className="shrink-0">观察样本</FieldLabel>
              <Select value={selected} onValueChange={setGroup}>
                <SelectTrigger id={`${id}-band`} className="h-8 w-auto"><SelectValue /></SelectTrigger>
                <SelectContent><SelectGroup>
                  {Object.entries(bands).map(([key, label]) => latest.groups[key]?.eligible ?
                    <SelectItem key={key} value={key}>{label}</SelectItem> : null)}
                </SelectGroup></SelectContent>
              </Select>
            </Field>
          </FieldGroup>
        </CardContent>
      </Card>
      {counts ? <><LimitSummary item={counts} render={render} /><CohortTable item={counts} render={render} /></> :
        <Card><CardContent className="p-4"><EmptyState title="该涨跌幅限制下暂无可用样本" /></CardContent></Card>}
      <Card>
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-2 px-4 py-3">
          <CardTitle asChild className="text-sm"><h3>近 30 个交易日</h3></CardTitle>
          <Button type="button" variant="outline" size="sm" aria-expanded={history} aria-controls={`${id}-history`}
            onClick={() => setHistory((value) => !value)}>{history ? "收起历史" : "查看历史"}</Button>
        </CardHeader>
        <div id={`${id}-history`} className="min-w-0" hidden={!history}>
          {history && data ? <History data={data} group={selected} /> : null}
        </div>
      </Card>
      <details className="text-xs text-muted-foreground">
        <summary className="cursor-pointer">样本与统计口径</summary>
        <p className="mt-2 leading-relaxed">
          当日排除全天停牌 {size(latest.suspended)} 只、缺失限价 {size(latest.missing_limit)} 只、
          非标准限价 {size(latest.atypical_limit)} 只、行情不可用 {size(latest.unusable_quote)} 只。
          按供应商当日限价分组；风险警示组可与限幅组重叠。上市首日沿用市场日线样本口径排除。
        </p>
        <p className="mt-2 leading-relaxed">
          晋级样本为昨日至少两连板且今日可核验的股票。断板日之前至少两连板，断板日有有效行情且收盘未封涨停。
          昨日强势取观察组有效股票涨幅前 10% 中的正收益股，严重亏损为当日跌幅达到 5%。
          收益以除权昨收为基准，一字涨跌停样本单列。阶段结合全 A 样本的近 20 日分布与相邻日变化识别，
          高潮使用触板率与涨停家数的 90% 分位，分歧参考炸板率的 75% 分位。
        </p>
      </details>
    </>}
  </section>;
}

function PhaseSummary({ phase }: { phase: Phase | null }) {
  const stage = phase ? phases[phase.state] : null;
  return <div className="grid gap-1">
    <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
      <span className="text-xs text-muted-foreground">全 A 情绪阶段</span>
      <Badge variant="secondary">{stage?.label ?? "样本待补"}</Badge>
      {stage ? <span className="text-xs text-muted-foreground">{stage.posture}</span> : null}
    </div>
    {phase?.evidence.length ? <p className="text-xs text-muted-foreground">
      {phase.evidence.map((item) => evidenceLabels[item] ?? item).join(" · ")}
    </p> : null}
  </div>;
}

function LimitSummary({ item, render }: { item: Counts; render: RenderMetric }) {
  const data: (MoodMetric & { value: string; note?: string; comparison?: MoodMetric })[] = [
    { key: "sealed", unit: "count", label: "收盘涨停／跌停", value: `${size(item.sealed)}／${size(item.limit_down)}`,
      comparison: { key: "limit_down", label: "收盘跌停", unit: "count" }, note: `${size(item.eligible)} 只有效` },
    { key: "touch_ratio", unit: "percent", label: "涨停触板率", value: ratio(item.touch_ratio), note: `${size(item.touched)} 只触板` },
    { key: "failure_ratio", unit: "percent", label: "炸板率", value: ratio(item.failure_ratio), note: `${size(item.failed)} 只触板未封` },
    { key: "promotion_ratio", unit: "percent", label: "连板晋级率", value: ratio(item.promotion_ratio),
      note: `${size(item.promotion_count)}／${size(item.promotion_eligible)} 晋级 · ${size(item.promotion_unavailable)} 只未核验` },
    { key: "max_streak", unit: "count", label: "最高连板", value: `${item.streak_lower_bound ? "至少 " : ""}${size(item.max_streak)} 板` },
  ];
  return <Card><CardContent className="grid grid-cols-2 gap-4 px-4 py-4 sm:grid-cols-3 xl:grid-cols-5">
    {data.map(({ label, key, unit, value, note, comparison }) => <dl key={key} className="min-w-0">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-1 text-xl font-semibold leading-tight tabular-nums">{render({ key, label: key === "sealed" ? "收盘涨停" : label, unit }, value, comparison)}</dd>
      {note ? <dd className="mt-1 text-xs text-muted-foreground">{note}</dd> : null}
    </dl>)}
  </CardContent></Card>;
}

function CohortTable({ item, render }: { item: Counts; render: RenderMetric }) {
  const cohorts = [
    { key: "sealed_return", name: "昨日涨停", values: item.sealed_return },
    { key: "broken_return", name: "昨日断板", values: item.broken_return },
    { key: "strong_return", name: "昨日强势", values: item.strong_return },
  ];
  return <Card className="min-w-0">
    <CardHeader className="px-4 py-3"><CardTitle asChild className="text-sm"><h3>昨日股票池今日表现</h3></CardTitle></CardHeader>
    <DataTable aria-label="昨日股票池今日收益" rows={cohorts}
      columns={[
        { label: "股票池", value: r => r.name, className: "pl-4" },
        { label: "收盘均值", value: r => r.values?.mean },
        { label: "中位数", value: r => r.values?.median },
        { label: "正收益占比", value: r => r.values?.positive_ratio, className: "text-right" },
        { label: "开盘溢价", value: r => r.values?.opening_mean },
        { label: "严重亏损占比", value: r => r.values?.severe_loss_ratio, className: "text-right" },
        { label: "有效／形成", value: r => r.values?.eligible },
        { label: "其中一字", value: r => r.values?.locked },
        { label: "剔除一字均值", value: r => r.values?.mean_excluding_locked },
      ]}>
      {(shown) => shown.map(({ name, key, values }) => {
        const metric = (field: string, label: string, value: string, unit: MoodMetric["unit"] = "percent") =>
          render({ key: `${key}.${field}`, label: `${name} · ${label}`, unit }, value);
        return <TableRow key={name} className="tabular-nums">
          <TableHead scope="row" className="pl-4">{name}</TableHead>
          <TableCell className={cn("text-right font-medium", marketTone(values?.mean ?? null))}>{metric("mean", "收盘均值", premium(values?.mean))}</TableCell>
          <TableCell className="text-right">{metric("median", "中位数", premium(values?.median))}</TableCell>
          <TableCell className="text-right">{metric("positive_ratio", "正收益占比", ratio(values?.positive_ratio))}</TableCell>
          <TableCell className="text-right">{metric("opening_mean", "开盘溢价", premium(values?.opening_mean))}</TableCell>
          <TableCell className="text-right">{metric("severe_loss_ratio", "严重亏损占比", ratio(values?.severe_loss_ratio))}</TableCell>
          <TableCell className="text-right">{render({ key: `${key}.eligible`, label: `${name} · 有效样本数`, unit: "count" },
            values ? `${size(values.eligible)}／${size(values.formed)}` : "—", { key: `${key}.formed`, label: `${name} · 形成样本数`, unit: "count" })}</TableCell>
          <TableCell className="text-right">{metric("locked", "一字板样本数", size(values?.locked), "count")}</TableCell>
          <TableCell className="pr-4 text-right">{metric("mean_excluding_locked", "剔除一字均值", premium(values?.mean_excluding_locked))}</TableCell>
        </TableRow>; })}
    </DataTable>
  </Card>;
}

function History({ data, group }: { data: Snapshot; group: string }) {
  return <>
    <SentimentChart days={data.trading_days} rows={data.rows} group={group} />
    <CardContent className="grid grid-cols-1 px-4 pb-3 sm:px-4">
      <details className="min-w-0 text-sm">
        <summary className="cursor-pointer font-medium">历史明细</summary>
        <div className="mt-2 min-w-0 [&>div]:max-h-64">
          <DataTable aria-label="情绪与接力历史" rows={data.rows} pageSize={15} initialSort={{ column: 0, direction: "descending" }} resetKey={group}
            columns={[
              { label: "交易日", value: r => r.trade_date },
              { label: "涨停", value: r => r.groups[group]?.sealed },
              { label: "跌停", value: r => r.groups[group]?.limit_down },
              { label: "触板率", value: r => r.groups[group]?.touch_ratio },
              { label: "炸板率", value: r => r.groups[group]?.failure_ratio },
              { label: "最高连板", value: r => r.groups[group]?.max_streak },
              { label: "晋级率", value: r => r.groups[group]?.promotion_ratio },
              { label: "昨日涨停", value: r => r.groups[group]?.sealed_return?.mean },
              { label: "昨日断板", value: r => r.groups[group]?.broken_return?.mean },
              { label: "昨日强势", value: r => r.groups[group]?.strong_return?.mean },
              { label: "全 A 阶段", value: r => r.phase ? phases[r.phase.state].label : null },
            ]}>
            {(shown) => shown.map((day: Mood) => {
                const item = day.groups[group];
                return <TableRow key={day.trade_date} className="tabular-nums">
                  <TableHead scope="row">{day.trade_date}</TableHead>
                  <TableCell>{size(item?.sealed)}</TableCell><TableCell>{size(item?.limit_down)}</TableCell>
                  <TableCell>{ratio(item?.touch_ratio)}</TableCell><TableCell>{ratio(item?.failure_ratio)}</TableCell>
                  <TableCell>{item ? `${item.streak_lower_bound ? "至少 " : ""}${size(item.max_streak)}` : "—"}</TableCell>
                  <TableCell>{ratio(item?.promotion_ratio)}</TableCell>
                  <TableCell>{premium(item?.sealed_return?.mean)}</TableCell>
                  <TableCell>{premium(item?.broken_return?.mean)}</TableCell>
                  <TableCell>{premium(item?.strong_return?.mean)}</TableCell>
                  <TableCell>{day.phase ? phases[day.phase.state].label : "—"}</TableCell>
                </TableRow>;
              })}
          </DataTable>
        </div>
      </details>
    </CardContent>
  </>;
}
