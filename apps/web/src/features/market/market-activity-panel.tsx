"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useId, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { TableCell, TableHead, TableRow } from "@/components/ui/table";
import { DataTable } from "@/components/ui/data-table";
import { MetricHistoryButton, type HistoryMetric } from "@/features/metrics/metric-history";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import {
  formatMarketAmount, formatTurnoverRatio, marketPriceVolumeLabels, marketVolumeLabels,
} from "./market-activity-presentation";
import { formatMarketNumber, formatMarketPercent, marketTone } from "./market-monitor-client";

const ActivityChart = dynamic(
  () => import("./market-activity-chart").then((module) => module.MarketActivityChart),
  { ssr: false, loading: () => <LoadingState>正在打开成交历史…</LoadingState> },
);
type Activity = OpenApiSchemas["MarketActivityRead"];
type ActivityPoint = OpenApiSchemas["MarketActivityPointRead"];
type Industry = OpenApiSchemas["IndustryActivityRead"];
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const counts = new Intl.NumberFormat("zh-CN");
const signedCounts = new Intl.NumberFormat("zh-CN", { signDisplay: "exceptZero" });
const percentText = (value?: number | null) => value == null ? "—" : percent.format(value);
const pointsText = (value?: number | null) => value == null ? "—" : formatMarketNumber(value * 100, true);

export function MarketActivityPanel({ data, pending, error, retry }: {
  data?: Activity; pending: boolean; error: boolean; retry: () => void;
}) {
  const [showHistory, setShowHistory] = useState(false);
  const latest = data?.rows.at(-1);
  const loading = pending || data?.status === "loading";
  return <section aria-labelledby="market-activity-title" className="grid min-w-0 grid-cols-1 gap-3">
    <header className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
      <h2 id="market-activity-title" className="scroll-mt-24 text-base font-semibold">市场活跃度</h2>
      {latest ? <div className="flex flex-wrap items-center gap-3">
        <p className="text-xs text-muted-foreground">{latest.trade_date} 收盘 · 沪深北 A 股 · TuShare</p>
        <Button type="button" variant="outline" size="sm" aria-expanded={showHistory}
          aria-controls="market-activity-history" onClick={() => setShowHistory((shown) => !shown)}>
          成交历史
        </Button>
      </div> : null}
    </header>
    {latest ? <>
      {loading || error || data?.status === "incomplete" ? <p role="status" className="text-xs text-muted-foreground">
        {error ? "成交数据更新失败，显示上次结果。" :
          loading ? "正在补齐成交历史，先显示已核验数据。" : "部分交易日尚未核齐，显示已有数据。"}
      </p> : null}
      <ActivitySummary point={latest} />
      <div id="market-activity-history" hidden={!showHistory} className="min-w-0">
        {showHistory && data ? <ActivityHistory data={data} /> : null}
      </div>
      <IndustryTable data={data?.industry ?? null} status={data?.industry_status} retry={retry} />
      <details className="text-xs text-muted-foreground">
        <summary className="cursor-pointer">统计口径</summary>
        <p className="mt-2 leading-relaxed">
          成交额采用 TuShare 的沪深北普通 A 股日线字段，含上市首日，盘后定价成交另有口径。
          VR20 分母为此前 20 个交易日均额。历史分位用此前 60 个 VR20，样本不足时留空。
          量价关系以中证全指同日涨跌判断方向，旁列 AR 观察上涨参与度。成交额衡量已成交的交易规模。
        </p>
      </details>
    </> : <Card><CardContent className="p-4">
      {loading ? <LoadingState>正在核验全市场成交额…</LoadingState> :
        data?.status === "unconfigured" ? <EmptyState title="TuShare 数据源尚未启用"
          action={<Button asChild variant="outline" size="sm"><Link href="/data/sources">查看数据源</Link></Button>} /> :
          <EmptyState title="暂无已核验的全市场成交额"
            action={<Button variant="outline" size="sm" onClick={retry}>重试</Button>} />}
    </CardContent></Card>}
  </section>;
}

function ActivitySummary({ point }: { point: ActivityPoint }) {
  const metrics = [
    { label: "全市场成交额", key: "amount", unit: "amount" as HistoryMetric["unit"], value: formatMarketAmount(point.amount_cny), detail: `此前 20 日均额 ${formatMarketAmount(point.mean_amount_20_cny)}` },
    { label: "成交额比率 VR20", key: "vr20", unit: "number" as HistoryMetric["unit"], value: formatTurnoverRatio(point.vr20), detail: point.volume_band ? marketVolumeLabels[point.volume_band] : undefined },
    { label: "VR20 历史分位", key: "vr20Percentile", unit: "percent" as HistoryMetric["unit"], value: percentText(point.vr20_percentile_60), detail: "此前 60 个交易日" },
    {
      label: "量价关系", value: point.price_volume ? marketPriceVolumeLabels[point.price_volume] : "—",
      detail: `中证全指 ${formatMarketPercent(point.benchmark_return)} · AR ${percentText(point.advance_ratio)}`,
      tone: marketTone(point.benchmark_return),
    },
  ];
  return <Card>
    <CardContent className="grid grid-cols-2 gap-4 px-4 py-4 lg:grid-cols-4">
      {metrics.map(({ label, value, detail, tone, key, unit }) => <dl key={label} className="min-w-0">
        <dt className="text-sm text-muted-foreground">{label}</dt>
        <dd className={cn("mt-1 text-lg font-semibold leading-tight tabular-nums sm:text-xl", tone)}>{key && unit ? <MetricHistoryButton subject={{ scope: "market", symbol: "all", name: "A 股市场" }} metric={{ key, label, unit }}>{value}</MetricHistoryButton> : value}</dd>
        {detail ? <dd className="mt-1 text-xs text-muted-foreground">{detail}</dd> : null}
      </dl>)}
    </CardContent>
  </Card>;
}

function ActivityHistory({ data }: { data: Activity }) {
  return <Card className="min-w-0">
    <CardHeader className="px-4 py-3"><CardTitle asChild className="text-sm"><h3>近 60 个交易日</h3></CardTitle></CardHeader>
    <ActivityChart days={data.trading_days} rows={data.rows} />
    <CardContent className="grid grid-cols-1 px-4 pb-3">
      <details className="min-w-0 text-sm">
        <summary className="cursor-pointer font-medium">历史日线</summary>
        <div className="mt-2 min-w-0 [&>div]:max-h-64">
          <DataTable aria-label="市场活跃度历史" rows={data.rows} pageSize={15} initialSort={{ column: 0, direction: "descending" }}
            columns={[
              { label: "交易日", value: r => r.trade_date },
              { label: "成交额", value: r => r.amount_cny },
              { label: "VR20", value: r => r.vr20 },
              { label: "历史分位", value: r => r.vr20_percentile_60 },
              { label: "中证全指", value: r => r.benchmark_return },
              { label: "AR", value: r => r.advance_ratio },
              { label: "量价关系", value: r => r.price_volume ? marketPriceVolumeLabels[r.price_volume] : null },
            ]}>
            {(shown) => shown.map((point) => <TableRow key={point.trade_date} className="tabular-nums">
                <TableHead scope="row">{point.trade_date}</TableHead>
                <TableCell>{formatMarketAmount(point.amount_cny)}</TableCell><TableCell>{formatTurnoverRatio(point.vr20)}</TableCell>
                <TableCell>{percentText(point.vr20_percentile_60)}</TableCell>
                <TableCell className={marketTone(point.benchmark_return)}>{formatMarketPercent(point.benchmark_return)}</TableCell>
                <TableCell>{percentText(point.advance_ratio)}</TableCell>
                <TableCell>{point.price_volume ? marketPriceVolumeLabels[point.price_volume] : "—"}</TableCell>
              </TableRow>)}
          </DataTable>
        </div>
      </details>
    </CardContent>
  </Card>;
}

function IndustryTable({ data, status, retry }: { data: Industry | null; status?: Activity["industry_status"]; retry: () => void }) {
  const id = useId();
  const [improvingOnly, setImprovingOnly] = useState(false);
  const rows = (data?.rows ?? []).filter((row) => !improvingOnly || row.jointly_improving);
  return <Card className="min-w-0">
    <CardHeader className="px-4 py-3">
      <CardTitle asChild className="text-sm"><h3>行业成交结构</h3></CardTitle>
      {data ? <p className="text-xs text-muted-foreground">
        {data.trade_date} · 申万 2021 一级行业 · 已分类成交额 {percentText(data.classified_share)}
        {data.unclassified_amount_cny > 0 ? ` · 未分类 ${formatMarketAmount(data.unclassified_amount_cny)}` : ""}
      </p> : null}
    </CardHeader>
    {!data ? <CardContent className="p-4 pt-0">
      {status === "loading" ? <LoadingState>正在核验申万行业历史成分…</LoadingState> :
        <EmptyState title="行业成交结构暂不可用"
          action={<Button variant="outline" size="sm" onClick={retry}>重试</Button>} />}
    </CardContent> : <>
      <FieldGroup className="flex-row flex-wrap items-center gap-x-5 gap-y-2 px-4 pb-3">
        <Field orientation="horizontal" className="w-auto gap-2">
          <Checkbox id={`${id}-improving`} checked={improvingOnly} onCheckedChange={(value) => setImprovingOnly(value === true)} />
          <FieldLabel htmlFor={`${id}-improving`}>仅看三项改善</FieldLabel>
        </Field>
      </FieldGroup>
      {rows.length ? <div className="min-w-0 [&>div]:max-h-96">
        <DataTable aria-label="申万一级行业成交结构" rows={rows} pageSize={15} initialSort={{ column: 2, direction: "descending" }} resetKey={String(improvingOnly)}
          columns={[
            { label: "行业", value: r => r.name, className: "pl-4" },
            { label: "成交额", value: r => r.amount_cny, className: "text-right" },
            { label: "占比", value: r => r.share, className: "text-right" },
            { label: "占比五日变动", value: r => r.share_change_5, className: "text-right" },
            { label: "相对强度", value: r => r.relative_strength_5, className: "text-right" },
            { label: "相对强度变化", value: r => r.relative_strength_change_5, className: "text-right" },
            { label: "上涨／有效", value: r => r.up, className: "text-right" },
            { label: "上涨家数变动", value: r => r.up_change_5, className: "pr-4 text-right" },
          ]}>
          {(shown) => shown.map((row) => <TableRow key={row.industry_code} className="tabular-nums">
              <TableHead scope="row" className="pl-4 text-foreground">
                {row.name}{row.jointly_improving ? <Badge variant="secondary" className="ml-2">三项改善</Badge> : null}
              </TableHead>
              <TableCell className="text-right">{formatMarketAmount(row.amount_cny)}</TableCell>
              <TableCell className="text-right">{percentText(row.share)}</TableCell>
              <TableCell className={cn("text-right", marketTone(row.share_change_5))}>{pointsText(row.share_change_5)}</TableCell>
              <TableCell className={cn("text-right", marketTone(row.relative_strength_5))}>{pointsText(row.relative_strength_5)}</TableCell>
              <TableCell className={cn("text-right", marketTone(row.relative_strength_change_5))}>
                {pointsText(row.relative_strength_change_5)}
              </TableCell>
              <TableCell className="text-right">{counts.format(row.up)}／{counts.format(row.eligible)}</TableCell>
              <TableCell className="pr-4 text-right">{row.up_change_5 == null ? "—" : signedCounts.format(row.up_change_5)}</TableCell>
            </TableRow>)}
        </DataTable>
      </div> : <CardContent className="px-4 pb-3"><EmptyState title="当前没有同时改善的行业" /></CardContent>}
      <p className="px-4 pb-4 pt-3 text-xs leading-relaxed text-muted-foreground">
        占比和上涨家数与 {data.previous_date ?? "五个交易日前"} 对比。相对强度为行业等权较全 A 等权的五日收益差，
        变化与前一组五日相比。占比变动与相对强度均以百分点计。
      </p>
    </>}
  </Card>;
}
