"use client";

import dynamic from "next/dynamic";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ValueTrack } from "@/components/visualization/value-track";
import { MetricChartButton, MetricHistoryButton, type HistorySubject } from "@/features/metrics/metric-history";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { formatRegimeMetric, metric, returnReadings, strengthReadings, type RegimeMetric } from "./market-regime-metrics";

const SectorStrengthMap = dynamic(() => import("./sector-strength-map").then((module) => module.SectorStrengthMap), {
  loading: () => <LoadingState>正在绘制行业收益分布</LoadingState>,
  ssr: false,
});

type Regime = OpenApiSchemas["MarketRegimeV5Read"];
const quadrants = {
  wide_persistent: ["高分化 · 高留存", "行业收益差距较大，强势席位相对稳定。"],
  wide_fast: ["高分化 · 低留存", "行业收益差距较大，强势席位更替较多。"],
  narrow_persistent: ["低分化 · 高留存", "行业收益差距较小，强势席位相对稳定。"],
  narrow_fast: ["低分化 · 低留存", "行业收益差距较小，强势席位更替较多。"],
} as const;
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });

export function MarketRotationEvidence({ data, tradeDate }: { data: Regime; tradeDate?: string | null }) {
  const r = data.rotation;
  const byCode = new Map(data.sectors.map((row) => [row.symbol, row]));
  const points = data.sectors.flatMap(({ symbol, name, absolute_return20, relative_log_return20 }) =>
    absolute_return20 == null || relative_log_return20 == null ? [] :
      [{ id: symbol, name, absolute: absolute_return20, excess: relative_log_return20 }])
    .sort((a, b) => b.excess - a.excess);
  const prior = r.previous_leaders ?? [];
  const latest = r.current_leaders ?? [];
  const paired = prior.length === r.top_k && latest.length === r.top_k;
  return <div className="grid min-w-0 gap-4 xl:grid-cols-2">
    <Card variant="flat">
      <CardHeader>
        <CardTitle asChild><h3>绝对收益与行业相对强度</h3></CardTitle>
        <CardDescription>相对强度取行业与中证全指同期对数收益之差。左上象限为下跌但相对抗跌。</CardDescription>
      </CardHeader>
      {tradeDate && points.length ? <SectorStrengthMap points={points} tradeDate={tradeDate}
        total={r.expected_industries ?? data.sectors.length} period="20" logRelative renderAction={(symbol) => {
          const row = byCode.get(symbol);
          if (!row) return null;
          const subject: HistorySubject = { scope: "sector", symbol, name: row.name, asOf: tradeDate };
          const absolute = metric("absolute20", "20 日行业绝对收益", row.absolute_return20, "行业指数 20 个交易日的累计收益。");
          const relative = metric("relativeLog20", "20 日行业相对强度", row.relative_log_return20,
            "行业 20 日对数收益减去同期中证全指对数收益。", { unit: "percent", unitLabel: "相对对数收益（%）" });
          const initial = [absolute, relative].map((item) => ({ subject, metric: item }));
          return <div className="grid gap-1.5">
            <p className="text-xs font-medium">{strengthReadings[row.strength_reading ?? "unknown"]}</p>
            <MetricChartButton initial={initial} title={`${row.name} · 绝对与相对收益`}>比较历史收益</MetricChartButton>
          </div>;
        }} /> : <CardContent><EmptyState title="暂无同日行业与基准收益">待行业指数与中证全指收盘行情齐备后显示。</EmptyState></CardContent>}
    </Card>
    <Card variant="flat">
      <CardHeader>
        <CardTitle asChild><h3>强势行业席位与轮动四象限</h3></CardTitle>
        <CardDescription>比较相隔五个交易日的前 {r.top_k} 席。收益并列时按行业代码确定席位，整体排名相关采用平均秩。</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3">
        {paired ? <Table aria-label="强势行业席位变动">
          <TableHeader><TableRow><TableHead scope="col">名次</TableHead><TableHead scope="col">五日前</TableHead>
            <TableHead scope="col">当前</TableHead></TableRow></TableHeader>
          <TableBody>{latest.map((symbol, rank) => <TableRow key={symbol}>
            <TableHead scope="row" className="tabular-nums">{rank + 1}</TableHead>
            <TableCell>{byCode.get(prior[rank])?.name ?? prior[rank]}
              {!latest.includes(prior[rank]) ? <span className="ml-1 text-xs text-muted-foreground">退出</span> : null}</TableCell>
            <TableCell>{byCode.get(symbol)?.name ?? symbol}<span className="ml-1 text-xs text-muted-foreground">
              {prior.includes(symbol) ? "留存" : "新进"}
            </span></TableCell>
          </TableRow>)}</TableBody>
        </Table> : <EmptyState title="前排席位样本未齐">两期完整行业排名齐备后显示。</EmptyState>}
        <div className="grid grid-cols-2 gap-2" aria-label="行业分化与留存四象限" role="group">
          {Object.entries(quadrants).map(([key, [label]]) => <Card key={key} variant="inset" density="compact">
            <CardContent className="flex flex-wrap items-center gap-1.5 text-xs">
              {label}{key === r.quadrant ? <Badge className="tabular-nums">当前</Badge> : null}
            </CardContent>
          </Card>)}
        </div>
        {r.quadrant ? <p className="text-sm font-medium">{quadrants[r.quadrant][1]}</p> : null}
        <p className="text-xs leading-5 text-muted-foreground">四象限按 20 日行业离散度与前排留存率划分。
          {data.thresholds.industry_dispersion != null && data.thresholds.strong_persistence != null
            ? `高分化基线为 ${percent.format(data.thresholds.industry_dispersion)}，高留存基线为 ${percent.format(data.thresholds.strong_persistence)}。` : null}
        </p>
      </CardContent>
    </Card>
  </div>;
}

export function MarketReturnEvidence({ data, tradeDate }: { data: Regime; tradeDate?: string | null }) {
  const m = data.measurements;
  const subject: HistorySubject = { scope: "market", symbol: "all", name: "中证全指", asOf: tradeDate ?? undefined };
  const breakdown: { daily: RegimeMetric; accumulated: RegimeMetric }[] = [
    { daily: metric("overnight", "隔夜对数收益", m.benchmark_overnight_return, "当日开盘价相对于上一交易日收盘价的对数收益。", { unit: "percent", chart: "bar" }),
      accumulated: metric("overnight20", "近 20 日隔夜贡献", m.benchmark_overnight_return20, "最近 20 个完整交易日的隔夜对数收益之和。") },
    { daily: metric("intraday", "日内对数收益", m.benchmark_intraday_return, "当日收盘价相对于开盘价的对数收益。", { unit: "percent", chart: "bar" }),
      accumulated: metric("intraday20", "近 20 日日内贡献", m.benchmark_intraday_return20, "最近 20 个完整交易日的日内对数收益之和。") },
    { daily: metric("closeReturn", "收盘到收盘对数收益", m.benchmark_close_return, "隔夜与日内对数收益的合计，等于当日收盘相对于上日收盘的对数收益。"),
      accumulated: metric("closeReturn20", "近 20 日合计", m.benchmark_close_return20, "最近 20 个完整交易日的收盘到收盘对数收益之和。") },
  ];
  const scale = Math.max(0, ...breakdown.map(({ accumulated }) => Math.abs(accumulated.value ?? 0)));
  const daily = breakdown.map(({ daily }) => ({ subject, metric: daily }));
  const accumulated = breakdown.map(({ accumulated }) => ({ subject, metric: accumulated }));
  return <Card variant="flat">
    <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
      <div className="grid gap-1">
        <CardTitle asChild><h3>中证全指收益构成</h3></CardTitle>
        <CardDescription>{returnReadings[data.indicator_readings?.return_structure ?? "unknown"]}。隔夜、日内贡献可在对数收益口径下相加。</CardDescription>
      </div>
      <div className="flex flex-wrap gap-2">
        <MetricChartButton initial={daily} title="日度隔夜、日内与合计">比较每日收益</MetricChartButton>
        <MetricChartButton initial={accumulated} title="滚动 20 日收益贡献">比较滚动贡献</MetricChartButton>
      </div>
    </CardHeader>
    <CardContent>
      <Table aria-label="中证全指当日与近 20 日对数收益">
        <TableHeader><TableRow><TableHead scope="col">构成</TableHead><TableHead scope="col" numeric>当日</TableHead>
          <TableHead scope="col" numeric>近 20 日累计</TableHead></TableRow></TableHeader>
        <TableBody>{breakdown.map((row) => <TableRow key={row.daily.key}>
          <TableHead scope="row" className="whitespace-normal">{row.daily.label}
            <span className="block text-xs font-normal text-muted-foreground">{row.daily.description}</span>
          </TableHead>
          <TableCell numeric><MetricHistoryButton subject={subject} metric={row.daily}>{formatRegimeMetric(row.daily, true)}</MetricHistoryButton></TableCell>
          <TableCell numeric className="min-w-24">
            <MetricHistoryButton subject={subject} metric={row.accumulated}>{formatRegimeMetric(row.accumulated, true)}</MetricHistoryButton>
            {row.accumulated.value != null ? <ValueTrack value={row.accumulated.value} scale={scale} signed className="mt-1" /> : null}
          </TableCell>
        </TableRow>)}</TableBody>
      </Table>
    </CardContent>
  </Card>;
}
