import { useState } from "react";

import { WorkspaceBoardChoices } from "@/components/layout/workspace-board-controls";
import { WorkspaceSplit } from "@/components/layout/page-layout";
import { ValueTrack } from "@/components/visualization/value-track";
import { WorkspaceBoardHeader, WorkspaceBoardHighlights } from "@/components/layout/workspace-board-layout";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FactGrid } from "@/components/ui/fact-grid";
import { formatChinaDateTime } from "@/lib/time";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { evaluationFilters as dailyStates, factorObjectLabels } from "./factor-catalog-query";
import { FactorIcScope } from "./factor-ic-scope";
import { FactorFormula } from "./factor-formula";

export type Daily = OpenApiSchemas["FactorDailySummary"];
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
export function dailyValue(value?: number | null, ratio = false) {
  return value == null ? "—" : (ratio ? percent : number).format(value);
}

const metricLabels: Record<string, string> = {
  ic: "IC", rank_ic: "Rank IC", pearson_icir: "ICIR", rank_icir: "Rank ICIR",
  ic_positive_ratio: "IC 正值占比", rank_ic_positive_ratio: "Rank IC 正值占比",
  paired_count: "配对样本", coverage_rate: "覆盖率", ic_section_count: "有效截面数",
  monotonicity: "分组单调性", long_short_return: "高低组收益差", top_bucket_target_turnover: "最高组目标单边换手率",
};

export function metricStatus(daily?: Daily) {
  if (!daily || !["sampled", "available"].includes(daily.state)) return "—";
  if (!daily.missing_metrics) return "待核验";
  return daily.missing_metrics.length ? `缺 ${daily.missing_metrics.length} 项` : "核心指标齐全";
}

function MetricCheck({ report }: { report: Daily }) {
  const missing = report.missing_metrics ?? [];
  const single = report.mode === "time_series";
  const label = (key: string) => single && key === "ic" ? "Pearson 相关"
    : single && key === "rank_ic" ? "Spearman 相关" : metricLabels[key] ?? "其他指标";
  return <div className="flex flex-wrap items-center gap-2 text-sm" aria-label="核心指标核验">
    <Badge variant="outline">{metricStatus(report)}</Badge>
    <span className="text-muted-foreground">{!report.missing_metrics ? "下次日评估时核验适用指标。"
      : missing.length ? `缺少${missing.map(label).join("、")}，不计为零。`
        : single ? "已核验时序相关性与样本覆盖。" : "已核验预测能力、稳定性、分组表现与样本覆盖。"}</span>
  </div>;
}

export function DailyStatus({ state, daily }: { state: keyof typeof dailyStates; daily?: Daily }) {
  const object = factorObjectLabels[daily?.object_type as keyof typeof factorObjectLabels];
  return <div className="grid justify-items-start gap-1 whitespace-nowrap">
    <Badge variant={state === "failed" ? "destructive" : state === "available" ? "secondary" : "outline"}>
      {dailyStates[state]}
    </Badge>
    {daily && <span className="text-xs tabular-nums text-muted-foreground">{formatChinaDateTime(daily.checked_at).split(" ")[0]}</span>}
    {object && <span className="text-xs text-muted-foreground">{object}{daily?.mode === "time_series" ? " · 时序" : daily?.mode === "cross_section" ? " · 截面" : ""}</span>}
  </div>;
}

export function RankTrend({ values, scale }: { values: readonly number[]; scale?: number }) {
  if (values.length < 2) return null;
  const peak = scale ?? Math.max(...values.map(Math.abs), 0.0001);
  const x = (index: number) => 2 + 108 * index / (values.length - 1);
  const y = (value: number) => 16 - value * 13 / peak;
  const description = `最近 ${values.length} 个有效截面，Rank IC 从 ${dailyValue(values[0])} 到 ${dailyValue(values.at(-1))}，纵轴范围 ±${dailyValue(peak)}`;
  return <svg viewBox="0 0 112 32" role="img" aria-label={description} className="h-8 w-28 text-primary">
    <title>{description}</title>
    <path d="M0 16H112" className="stroke-muted-foreground/50" strokeDasharray="3 3" />
    <polyline points={values.map((v, i) => `${x(i)},${y(v)}`).join(" ")} fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinejoin="round" />
    <circle cx="110" cy={y(values[values.length - 1])} r="2.4" fill="currentColor" />
  </svg>;
}

export function recentRanks(daily?: Daily, limit?: number) {
  const series = daily?.mode !== "time_series" && (daily?.state === "available" || daily?.state === "sampled")
    ? daily.rank_series ?? [] : [];
  const values = limit ? series.slice(-limit) : series;
  const positive = values.filter((value) => value > 0).length;
  return { values, positive, latest: values.at(-1), ratio: values.length ? positive / values.length : null };
}

function RecentRankPlot({ values, daily }: {
  values: number[];
  daily: Daily;
}) {
  const [offset, select] = useState<number>();
  const total = daily.rank_series?.length ?? 0;
  const dates = daily.rank_dates?.length === total ? daily.rank_dates.slice(-values.length) : [];
  const counts = daily.rank_counts?.length === total ? daily.rank_counts.slice(-values.length) : [];
  const last = values.length - 1;
  const active = last - Math.min(offset ?? 0, last);
  const peak = Math.max(0.0001, ...values.map(Math.abs));
  const label = (index: number) => [
    dates[index] ?? (index === last ? "最新截面" : `第 ${index + 1} 个截面`),
    counts[index] == null ? null : `${dailyValue(counts[index])} 个配对`,
  ].filter(Boolean).join(" · ");
  return <figure aria-label="近期 Rank IC 走势" className="grid min-w-0 gap-2">
    <figcaption className="flex flex-wrap items-center justify-between gap-2 text-sm">
      <span className="font-medium">Rank IC 走势</span>
      <span aria-live="polite" className="tabular-nums">{label(active)} · Rank IC <strong>{dailyValue(values[active])}</strong></span>
    </figcaption>
    <div className="flex gap-2">
      <div className="flex flex-col justify-between text-right text-xs tabular-nums text-muted-foreground">
        <span>{dailyValue(peak)}</span><span>0</span><span>{dailyValue(-peak)}</span>
      </div>
      <div className="relative my-2 flex h-36 min-w-0 flex-1 border-y focus-visible:outline-2 focus-visible:outline-ring sm:h-44"
        role="slider" tabIndex={0} aria-label="查看截面 Rank IC" aria-valuemin={1} aria-valuemax={values.length}
        aria-valuenow={active + 1} aria-valuetext={`${label(active)}，Rank IC ${dailyValue(values[active])}`}
        onKeyDown={(event) => {
          const targets: Record<string, number> = { Home: 0, End: last, ArrowRight: active + 1, ArrowUp: active + 1,
            ArrowLeft: active - 1, ArrowDown: active - 1 };
          if (!Object.hasOwn(targets, event.key)) return;
          event.preventDefault();
          select(last - Math.max(0, Math.min(last, targets[event.key])));
        }}>
        <div className="absolute inset-x-0 top-1/2 border-t border-dashed border-muted-foreground/60" />
        {values.map((value, index) => <div key={index} className={`relative flex-1 ${active === index ? "bg-primary/10" : ""}`}
          onPointerEnter={() => select(last - index)} onPointerDown={() => select(last - index)}>
          <div className={`absolute inset-x-[18%] mx-auto min-h-px max-w-9 bg-primary ${active === index ? "" : "opacity-60"}`}
            style={{ height: `${50 * Math.abs(value) / peak}%`, [value < 0 ? "top" : "bottom"]: "50%" }} />
        </div>)}
      </div>
    </div>
    <div className="flex justify-between gap-2 text-xs text-muted-foreground">
      <span>{dates[0] ?? "较早"}</span><span>有效截面 · 虚线为零</span><span>{dates.at(-1) ?? "最新"}</span>
    </div>
  </figure>;
}

function RankDistribution({ values }: { values: number[] }) {
  const counts = [
    { label: "正值", count: values.filter((value) => value > 0).length, color: "bg-primary" },
    { label: "零值", count: values.filter((value) => value === 0).length, color: "bg-muted-foreground/40" },
    { label: "负值", count: values.filter((value) => value < 0).length, color: "bg-chart-2" },
  ];
  return <figure className="grid content-center gap-4 rounded-lg bg-muted/40 p-4" aria-label="近期方向分布">
    <figcaption className="flex items-center justify-between gap-2 text-sm font-medium">
      截面分布<span className="text-xs text-muted-foreground">最近 {values.length} 期</span>
    </figcaption>
    <div aria-hidden="true" className="flex h-3 overflow-hidden rounded-sm">
      {counts.map(({ label, count, color }) => <span key={label} className={color} style={{ width: `${count / values.length * 100}%` }} />)}
    </div>
    <dl className="grid gap-2 text-sm tabular-nums">
      {counts.map(({ label, count, color }) => <div key={label} className="grid grid-cols-3 items-center">
        <dt className="flex items-center gap-2"><span className={`size-2 rounded-sm ${color}`} />{label}</dt>
        <dd className="text-right">{count} 期</dd>
        <dd className="text-right font-medium">{dailyValue(count / values.length, true)}</dd>
      </div>)}
    </dl>
    <p className="text-xs leading-5 text-muted-foreground">正负表示与远期收益的相关方向，需结合因子预期方向解读。</p>
  </figure>;
}

function TimeCorrelations({ report }: { report: Daily }) {
  const items = [{ name: "秩相关", value: report.rank_ic }, { name: "线性相关", value: report.ic }];
  return <figure aria-label="时序相关对比" className="grid gap-4 rounded-lg bg-muted/30 p-4">
    <figcaption className="text-sm font-medium">同一对象的因子值与远期收益</figcaption>
    {items.map(({ name, value }) => <div key={name} className="grid grid-cols-[4rem_1fr_4.5rem] items-center gap-2 text-sm">
      <span>{name}</span>
      <div aria-hidden="true" className="relative h-4 rounded-sm bg-muted">
        <span className="absolute inset-y-0 left-1/2 border-l border-muted-foreground" />
        {value != null && <span className="absolute inset-y-0 rounded-sm bg-primary"
          style={{ width: `${Math.min(1, Math.abs(value)) * 50}%`, [value < 0 ? "right" : "left"]: "50%" }} />}
      </div>
      <span className="text-right font-medium tabular-nums">{value == null ? "—" : dailyValue(value)}</span>
    </div>)}
    <div className="ml-[4.5rem] mr-20 flex justify-between text-xs text-muted-foreground">
      <span>−1</span><span>0</span><span>+1</span>
    </div>
  </figure>;
}

const explanations = {
  pending: "尚未生成每日评估，盘后分批检查。",
  waiting: "缺少评估所需的标准数据。",
  insufficient: "可配对的样本不足，暂无法判断近期表现。可在因子评估中查看其他预测周期。",
  unsupported: "当前因子暂不适用每日评估。",
  failed: "最近一次检查失败，暂无本轮评估结果。",
  no_data: "当前范围暂无可评估的数据。",
  sampled: "",
  available: "",
};

function recentMean(series: (number | null)[] | undefined, total: number, size: number) {
  const samples = size && series?.length === total
    ? series.slice(-size).filter((value): value is number => value != null) : [];
  return {
    mean: samples.length ? samples.reduce((sum, value) => sum + value, 0) / samples.length : null,
    count: samples.length,
  };
}

function RecentAbility({ report, values, positive, ratio, onChange }: {
  report: Daily; values: number[]; positive: number; ratio: number | null; onChange: (size?: number) => void;
}) {
  const total = report.rank_series?.length ?? 0;
  const size = values.length;
  const ranges = [...[5, 10, 20].filter((n) => n < total), total];
  const dates = report.rank_dates?.length === total ? report.rank_dates.slice(-size) : [];
  const rank = recentMean(values, size, size);
  const ic = recentMean(report.ic_values, total, size);
  const spread = recentMean(report.spread_values, total, size);
  const countLabel = (count: number) => count ? `${count} / ${size} 个有效截面` : "暂无逐日数据";
  const reading = (value: number | null, percent = false) =>
    <span className="text-2xl font-semibold tracking-tight sm:text-3xl">{dailyValue(value, percent)}</span>;
  return <section aria-label="近期预测能力" className="border-b">
    <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-3 sm:px-4">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h3 className="text-sm font-semibold">近期预测能力</h3>
        <span className="text-sm tabular-nums text-muted-foreground">
          {dates.length ? `${dates[0]} 至 ${dates.at(-1)} · ` : ""}最近 {size} 个有效截面 · 未来 {report.horizon ?? 20} 个交易日
        </span>
      </div>
      {ranges.length > 1 && <WorkspaceBoardChoices label="近期截面范围" value={String(size)}
        options={ranges.map((n) => ({ value: String(n), label: `近 ${n} 期` }))}
        onChange={(next) => onChange(Number(next) === total ? undefined : Number(next))} />}
    </div>
    <WorkspaceBoardHighlights className="border-t sm:grid-cols-4" items={[
      { label: "近期 Rank IC 均值", value: <span className="text-primary">{reading(rank.mean)}</span>,
        detail: `最新 Rank IC ${dailyValue(values.at(-1))}` },
      { label: "近期 IC 均值", value: reading(ic.mean), detail: countLabel(ic.count) },
      { label: "近期正值占比", value: reading(ratio, true), detail: `Rank IC > 0 · ${positive} / ${size} 期` },
      { label: "高低组平均收益差", value: reading(spread.mean, true), detail: countLabel(spread.count) },
    ]} />
  </section>;
}

export function DailyOverview({ daily, state, direction, coverage, showRule, reason, open }: {
  daily?: Daily;
  state: keyof typeof explanations;
  direction?: string;
  coverage: OpenApiSchemas["FactorCoverageRead"];
  showRule: () => void;
  reason?: string | null;
  open: () => void;
}) {
  const report = state === "available" || state === "sampled" ? daily : undefined;
  const timeSeries = daily?.mode === "time_series";
  const [limit, setLimit] = useState<number>();
  const { latest, values, positive, ratio } = recentRanks(report, limit);
  const object = factorObjectLabels[daily?.object_type as keyof typeof factorObjectLabels];
  const context = [object, daily?.mode === "cross_section" ? "截面评估" : timeSeries ? "时序评估" : null,
    direction && direction !== "待研究" && `预期${direction}`].filter(Boolean).join(" · ");
  const comparison = latest != null && report?.rank_ic != null && latest !== 0 && report.rank_ic !== 0
    ? Math.sign(latest) === Math.sign(report.rank_ic) ? "与全期同向" : "与全期反向" : undefined;
  return <Card aria-label="每日评估摘要" className="min-w-0 overflow-hidden">
    <WorkspaceBoardHeader title={dailyStates[state]} description={context}
      actions={state !== "unsupported" && state !== "waiting"
        ? <Button type="button" size="sm" variant="outline" onClick={open}>查看多周期评估</Button> : undefined} />
    {report && !timeSeries && values.length > 0 && <RecentAbility report={report} values={values}
      positive={positive} ratio={ratio} onChange={setLimit} />}
    {daily && (report || state === "insufficient") && <FactorIcScope daily={daily} />}
    {report && timeSeries && <WorkspaceBoardHighlights className="sm:grid-cols-4" items={[
      { label: "Spearman 相关", value: dailyValue(report.rank_ic), detail: "时序秩相关" },
      { label: "配对样本", value: dailyValue(report.paired_count) },
      { label: "覆盖率", value: dailyValue(report.coverage_rate, true), detail: <ValueTrack value={report.coverage_rate} /> },
      { label: "行情截至", value: report.closed_through ?? "—" },
    ]} />}
    <CardContent className="grid min-w-0 gap-4">
      {explanations[state] && <p className="text-sm leading-6 [overflow-wrap:anywhere]">{explanations[state]}{reason && <span className="block text-muted-foreground">{reason}</span>}</p>}
      {report && <MetricCheck report={report} />}
      {report && (timeSeries ? <TimeCorrelations report={report} />
        : <>
          {values.length > 1 ? <WorkspaceSplit columns="right" className="gap-4 xl:items-stretch">
            <RecentRankPlot values={values} daily={report} />
            <RankDistribution values={values} />
          </WorkspaceSplit>
            : <p className="text-sm text-muted-foreground">有效截面不足两个，暂无法展示走势。</p>}
          <FactGrid columns={4} className="border-t pt-3" aria-label="全期评估对照" facts={[
            { label: "全期 Rank IC", value: dailyValue(report.rank_ic) },
            { label: "全期 Rank ICIR（未年化）", value: dailyValue(report.rank_icir) },
            { label: "最新 Rank IC 方向", value: comparison ?? "—" },
            { label: "全期正值占比", value: dailyValue(report.rank_ic_positive_ratio, true) },
            { label: "全期 IC", value: dailyValue(report.ic) },
            { label: "全期 ICIR（未年化）", value: dailyValue(report.pearson_icir) },
            { label: "有效 IC 截面数", value: dailyValue(report.ic_section_count) },
            { label: "全期 IC 正值占比", value: dailyValue(report.ic_positive_ratio, true) },
            { label: "全期高低组收益差", value: dailyValue(report.long_short_return, true) },
            { label: "分组单调性", value: dailyValue(report.monotonicity) },
            { label: "覆盖率", value: dailyValue(report.coverage_rate, true) },
            { label: "配对样本", value: dailyValue(report.paired_count) },
            ...(["stock", "etf"].includes(report.object_type ?? "") ? [
              { label: "最高组目标单边换手率", value: dailyValue(report.top_bucket_target_turnover, true) },
            ] : []),
            { label: "Rank IC 置信区间", value: report.rank_ic_interval?.length === 2
              ? report.rank_ic_interval.map((v) => dailyValue(v)).join(" 至 ") : "—" },
            { label: "Rank IC p 值", value: dailyValue(report.rank_ic_p_value) },
            { label: "跨周期校正 q 值", value: dailyValue(report.rank_ic_q_value) },
          ]} />
        </>)}
      {state === "insufficient" && daily && <FactGrid columns={3} facts={[
        { label: "配对样本", value: dailyValue(daily.paired_count) },
        { label: "覆盖率", value: dailyValue(daily.coverage_rate, true) },
        { label: "行情截至", value: daily.closed_through ?? "—" },
      ]} />}
      <div className="flex min-w-0 flex-wrap items-center justify-between gap-3 border-t pt-3">
        <FactorFormula coverage={coverage} compact />
        <Button type="button" size="sm" variant="outline" onClick={showRule}>查看因子规则</Button>
      </div>
      {daily && <div className="flex flex-wrap gap-x-5 gap-y-1 border-t pt-3 text-xs tabular-nums text-muted-foreground">
        {daily.closed_through && !timeSeries && state !== "insufficient" && <span>行情截至 {daily.closed_through}</span>}
        {daily.evaluated_at && <span>评估于 {formatChinaDateTime(daily.evaluated_at)}</span>}
        <span>检查于 {formatChinaDateTime(daily.checked_at)}</span>
      </div>}
    </CardContent>
  </Card>;
}
