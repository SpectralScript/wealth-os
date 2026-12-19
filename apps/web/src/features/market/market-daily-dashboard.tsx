"use client";

import { ActionLink } from "@/components/layout/action-link";
import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useMemo, useState, type ReactNode } from "react";

import { ExpandableCard } from "@/components/layout/expandable-card";
import { InlineGroup } from "@/components/layout/inline-group";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardHeading, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { TableCell, TableHead, TableRow } from "@/components/ui/table";
import { Fact } from "@/components/ui/fact-grid";
import { ValueTrack } from "@/components/visualization/value-track";
import { DataTable } from "@/components/ui/data-table";
import { strategyLabel } from "@/features/strategies/strategy-board-config";
import { useSession } from "@/features/auth/session-context";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { marketV5Label } from "./market-mechanisms";
import { formatTurnoverRatio } from "./market-activity-presentation";
import { MarketCloseSummary } from "./market-close-summary";
import type { MarketDirectionView } from "./market-direction-panel";
import { formatMarketNumber, formatMarketPercent, readMarketIntraday } from "./market-monitor-client";

type Environment = OpenApiSchemas["MarketEnvironmentRead"];
type Breadth = OpenApiSchemas["MarketBreadthRead"];
type Activity = OpenApiSchemas["MarketActivityRead"];
type Risk = OpenApiSchemas["MarketRiskRead"];
type Sentiment = OpenApiSchemas["MarketSentimentRead"];
type Intraday = OpenApiSchemas["MarketIntradayRead"];
type BreadthObservation = { date: string; ratio: number | null };

const BreadthChart = dynamic(
  () => import("./market-breadth-chart").then((module) => module.MarketBreadthChart),
  { ssr: false, loading: () => <div className="h-48"><LoadingState>正在打开广度走势…</LoadingState></div> },
);
const LiveBreadthChart = dynamic(
  () => import("./market-breadth-history").then((module) => module.MarketBreadthTrend),
  { ssr: false, loading: () => <LoadingState>正在打开广度走势</LoadingState> },
);
const emptyBenchmark = { name: "", values: [] };
const ratio = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const formatRatio = (value: number | null | undefined) => value == null ? "—" : ratio.format(value);
const dailySlope = (value: number | null | undefined) => value == null ? "—" : `${formatMarketPercent(value)}/日`;
const demoBreadth = [0.21, 0.23, 0.26, 0.24, 0.25, 0.28, 0.34, 0.39, 0.42, 0.48].map(
  (value, index) => ({ date: index === 9 ? "T" : `T-${9 - index}`, ratio: value }),
);

export function dashboardBreadth(data: Breadth | undefined, confirmedDate: string, period: 20 | 60 = 20): BreadthObservation[] {
  if (!data) return [];
  const rows = new Map(data.rows.map((row) => [row.trade_date, row.above_ma[period]?.ratio]));
  return (data.trading_days ?? []).filter((day) => day <= confirmedDate).slice(-10)
    .map((date) => ({ date, ratio: rows.get(date) ?? null }));
}

export function MarketDailyDashboard({ environment, breadth, activity, sentiment, risk, pending, error, retry,
  onViewTrend, benchmarks }: {
  environment?: Environment;
  breadth?: Breadth;
  activity?: Activity;
  sentiment?: Sentiment;
  risk?: Risk;
  pending: boolean;
  error: boolean;
  retry: () => void;
  onViewTrend?: (view: MarketDirectionView) => void;
  benchmarks?: ReactNode;
}) {
  const confirmed = environment?.state && environment.trade_date;
  return <section aria-label="收盘总览" className="grid min-w-0 gap-3">
    {confirmed ?
      <ClosingDashboard environment={environment} breadth={breadth} activity={activity} sentiment={sentiment} risk={risk}
        error={error} onViewTrend={onViewTrend} benchmarks={benchmarks} /> :
      <>
        {benchmarks}
        {!error && (pending || environment?.status === "loading") ?
          <LoadingState>正在核验收盘状态…</LoadingState> :
          environment?.status === "unconfigured" ? <EmptyState title="尚未启用收盘数据源"
            action={<Button asChild variant="outline" size="sm"><Link href="/data/sources">查看数据源</Link></Button>} /> :
            <EmptyState title="暂无可用的收盘状态"
              action={<Button variant="outline" size="sm" onClick={retry}>重新读取</Button>} />}
      </>}
  </section>;
}

function ClosingDashboard({ environment, breadth, activity, sentiment, risk, error, onViewTrend, benchmarks }: {
  environment: Environment; breadth?: Breadth; activity?: Activity; sentiment?: Sentiment; risk?: Risk; error: boolean;
  onViewTrend?: (view: MarketDirectionView) => void;
  benchmarks?: ReactNode;
}) {
  const { state, trade_date: day } = environment;
  if (!state || !day) return null;
  const status = error ? "unavailable" : environment.status;
  return <ContentLayout layout="grid" spacing="compact">
    <MarketCloseSummary state={state} regime={environment.regime_v5} day={day} status={status} activity={activity} sentiment={sentiment} risk={risk}
      onViewTrend={onViewTrend} overviewChart={<BreadthCard data={breadth} day={day} />} benchmarks={benchmarks} />
  </ContentLayout>;
}

export function MarketCloseExample() {
  const readouts = [
    { label: "中期趋势", value: "下跌", detail: "Slope60 " + dailySlope(-0.002) },
    { label: "短期趋势", value: "修复", detail: "Slope5 " + dailySlope(0.0065) },
    { label: "市场广度 B20", value: formatRatio(0.48), detail: "近 5 日 +23 个百分点" },
    { label: "市场活跃度", value: formatTurnoverRatio(1.35), detail: "当日成交额 / 此前 20 日均值" },
    { label: "短线情绪", value: "修复" },
    { label: "市场风险", value: "偏高" },
  ];
  return <ContentLayout layout="grid" spacing="compact">
    <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
      <h3 className="text-xl font-semibold tracking-tight">{marketV5Label("M4")}</h3>
      <Badge variant="outline">模拟数据</Badge>
    </div>
    <dl className="grid grid-cols-2 gap-x-4 gap-y-3 border-y py-3 sm:grid-cols-3 xl:grid-cols-6">
      {readouts.map(({ label, value, detail }) => <div key={label} className="min-w-0">
        <dt className="text-xs text-muted-foreground">{label}</dt>
        <dd className="mt-1 text-lg font-semibold tabular-nums">{value}</dd>
        {detail ? <dd className="mt-0.5 text-xs text-muted-foreground">{detail}</dd> : null}
      </div>)}
    </dl>
    <div className="grid min-w-0 gap-3 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <BreadthCard points={demoBreadth} />
      <Card variant="flat">
        <CardHeading level={4} size="small" title="研究方向" />
        <CardContent>
          <dl className="grid gap-2.5 text-sm">
            {[
              ["领涨板块", "电子、通信、计算机"], ["对照研究方向", strategyLabel("D")],
              ["风险控制", "谨慎观察"], ["重点失效条件", "广度修复逆转、再创新低"],
            ].map(([label, value]) => <div key={label} className="grid min-w-0 grid-cols-[auto_minmax(0,1fr)] gap-x-3">
              <dt className="text-muted-foreground">{label}</dt><dd className="font-medium">{value}</dd>
            </div>)}
          </dl>
        </CardContent>
      </Card>
    </div>
  </ContentLayout>;
}

function BreadthCard({ data, day, points: example }: { data?: Breadth; day: string; points?: never }
  | { data?: never; day?: never; points: BreadthObservation[] }) {
  const [period, setPeriod] = useState<20 | 60>(20);
  const points = useMemo(() => example ?? dashboardBreadth(data, day ?? "", period), [data, day, example, period]);
  const covered = points.filter((point) => point.ratio != null).length;
  const latest = points.at(-1);
  const fiveSessionsBack = points.at(-6);
  const change = latest?.ratio != null && fiveSessionsBack?.ratio != null
    ? `${formatMarketNumber((latest.ratio - fiveSessionsBack.ratio) * 100, true)} 个百分点` : "—";
  return <Card variant="flat" className="min-w-0">
    <CardHeader className="flex-row flex-wrap items-center justify-between gap-2 px-4 py-3">
      <CardTitle asChild className="text-sm"><h4>{example ? "近 10 个交易日市场广度" : "市场广度走势"}</h4></CardTitle>
      {!example ? <div className="flex gap-1" role="group" aria-label="市场广度均线周期">
        {([20, 60] as const).map((value) => <Button key={value} type="button" size="sm"
          aria-pressed={period === value} variant={period === value ? "secondary" : "ghost"}
          onClick={() => setPeriod(value)}>{value} 日均线</Button>)}
      </div> : null}
    </CardHeader>
    <CardContent className="grid min-w-0 gap-1 px-3 pb-3 pt-0">
      {points.length ? <dl className="grid grid-cols-2 gap-3 border-y border-border/55 px-1 py-2 sm:grid-cols-3">
        <Fact label="站上均线">{formatRatio(latest?.ratio)}</Fact>
        <Fact label="较 5 个交易日前">{change}</Fact>
        <Fact className="col-span-2 sm:col-span-1" label={`近期样本 ${covered} / ${points.length} 日`}>
          <ValueTrack value={covered} scale={points.length} className="mt-2" />
        </Fact>
      </dl> : null}
      <BreadthReadout key={period} points={points} period={period} day={day} />
    </CardContent>
  </Card>;
}

function BreadthReadout({ points, period = 20, day }: { points: BreadthObservation[]; period?: 20 | 60; day?: string }) {
  const [active, setActive] = useState<string>();
  const series = useMemo(() => ({
    dates: points.map((point) => point.date),
    lines: [{ name: `B${period}`, color: "--primary" as const, unit: "%" as const, values: points.map((point) => point.ratio == null ? null : 100 * point.ratio) }],
  }), [points, period]);
  const current = points.find((point) => point.date === active) ?? points.at(-1);
  if (day) return <LiveBreadthChart day={day} period={period} recent={points} />;
  if (!points.some((point) => point.ratio != null)) return <EmptyState title="暂无对应收盘日的广度序列" />;
  return <>
    <BreadthChart dates={series.dates} lines={series.lines} benchmark={emptyBenchmark}
      fixedRatio separateChange={false} onDate={setActive} compact ariaLabel={`近 10 日市场广度 B${period}`} />
    {current ? <p className="px-2 text-xs text-muted-foreground">
      {current.date} · 站上 {period} 日均线 {formatRatio(current.ratio)}
    </p> : null}
    <details className="mt-2 px-2 text-xs text-muted-foreground">
      <summary className="cursor-pointer">查看广度数值</summary>
      <dl className="mt-2 grid grid-cols-3 gap-2 sm:grid-cols-5">
        {points.map((point) => <div key={point.date}>
          <dt>{point.date}</dt><dd className="font-medium">{formatRatio(point.ratio)}</dd>
        </div>)}
      </dl>
    </details>
  </>;
}

export function useMarketIntraday(active: boolean) {
  const { accessToken, user } = useSession();
  return useQuery({
    queryKey: ["market-intraday", user?.id],
    queryFn: ({ signal }) => readMarketIntraday(accessToken!, signal),
    enabled: active && !!accessToken, retry: false, staleTime: 20_000, refetchInterval: 30_000,
  });
}

export function MarketIntradayDashboard({ query }: { query: ReturnType<typeof useMarketIntraday> }) {
  if (query.isPending) return <LoadingState>正在读取盘中观测…</LoadingState>;
  if (!query.data || query.data.status === "unavailable") return <EmptyState title="盘中观测暂不可用"
    action={<Button variant="outline" size="sm" onClick={() => void query.refetch()}>重试</Button>} />;
  if (query.data.status === "unconfigured") return <EmptyState title="尚未启用盘中数据源"
    action={<Button asChild variant="outline" size="sm"><Link href="/data/sources">查看数据源</Link></Button>} />;
  if (query.data.status === "closed") return <EmptyState title={`${query.data.trade_date} 休市`}>收盘确认页保留上一个交易日的市场状态。</EmptyState>;
  return <IntradayReadout data={query.data} />;
}

const captureLabels = { awaiting: "等待采集", observed: "已观测", missing: "未取得采集点", unverified: "数据未核验", closed: "休市" };
const beijingTime = new Intl.DateTimeFormat("zh-CN", { timeZone: "Asia/Shanghai", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });

export function IntradayReadout({ data }: { data: Intraday }) {
  const [selectedSlot, setSelectedSlot] = useState<string>();
  const selected = data.checkpoints.find(({ slot }) => slot === selectedSlot) ??
    data.checkpoints.filter(({ status, point }) => status === "observed" && point).at(-1) ?? data.checkpoints[0];
  const selectedPoint = selected?.status === "observed" ? selected.point : null;
  return <ContentLayout layout="grid" spacing="compact">
    <InlineGroup align="baseline">
      <Badge variant="outline">临时状态</Badge>
      <span className="text-xs text-muted-foreground">{data.trade_date} · 北京时间</span>
    </InlineGroup>
    {selected ? <Card variant="flat">
      <CardHeader className="flex-row flex-wrap items-center justify-between gap-2 border-b px-4 py-2">
        <CardTitle asChild><h3>观测快照</h3></CardTitle>
        <div role="group" aria-label="观测时点" className="flex flex-wrap gap-1">
          {data.checkpoints.map(({ slot }) => <Button key={slot} size="sm"
            variant={selected.slot === slot ? "secondary" : "ghost"} aria-pressed={selected.slot === slot}
            onClick={() => setSelectedSlot(slot)} className="tabular-nums">{slot}</Button>)}
        </div>
      </CardHeader>
      <CardContent>
        {selectedPoint ? <dl aria-label={`${selected.slot} 盘中快照`} className="grid grid-cols-2 gap-x-4 gap-y-2 sm:grid-cols-4">
          {[
            ["B20", formatRatio(selectedPoint.breadth20)],
            ["上涨占比", formatRatio(selectedPoint.advance_ratio)],
            ["极端下跌比例", formatRatio(selectedPoint.extreme_down_ratio)],
            ["成交额 / 历史同期", formatTurnoverRatio(selectedPoint.vr20_same_time)],
          ].map(([label, value]) => <div key={label} className="grid gap-0.5">
            <dt className="text-xs text-muted-foreground">{label}</dt><dd className="text-lg font-semibold tabular-nums">{value}</dd>
          </div>)}
        </dl> : <p role="status" className="text-sm text-muted-foreground">{selected.slot} · {captureLabels[selected.status]}</p>}
      </CardContent>
    </Card> : null}
    <DataTable aria-label="盘中定点观测" rows={data.checkpoints}
      columns={[
        { label: "观测点", value: r => r.slot, className: "sticky left-0 z-[1] whitespace-nowrap border-r bg-muted" },
        { label: "采集状态", value: r => captureLabels[r.status] },
        { label: "B20", value: r => r.point?.breadth20, className: "whitespace-nowrap text-right" },
        { label: "上涨占比", value: r => r.point?.advance_ratio, className: "whitespace-nowrap text-right" },
        { label: "极端下跌比例", value: r => r.point?.extreme_down_ratio, className: "whitespace-nowrap text-right" },
        { label: "成交额 / 历史同期", value: r => r.point?.vr20_same_time, className: "whitespace-nowrap text-right" },
        { label: "领涨行业", value: r => r.point?.leaders[0]?.name, className: "whitespace-nowrap" },
      ]}>
      {(shown) => shown.map(({ slot, status, point }) => <TableRow key={slot} className="tabular-nums">
          <TableHead scope="row" className="sticky left-0 z-[1] whitespace-nowrap border-r bg-card">{slot}</TableHead>
          <TableCell className="whitespace-nowrap">{captureLabels[status]}
            {point ? <time className="block text-xs text-muted-foreground" dateTime={point.observed_at}>{beijingTime.format(new Date(point.observed_at))}</time> : null}
          </TableCell>
          <TableCell className="text-right">{formatRatio(point?.breadth20)}</TableCell>
          <TableCell className="text-right">{formatRatio(point?.advance_ratio)}</TableCell>
          <TableCell className="text-right">{formatRatio(point?.extreme_down_ratio)}</TableCell>
          <TableCell className="whitespace-nowrap text-right">
            {formatTurnoverRatio(point?.vr20_same_time)}
            {point?.amount_cny != null ? <span className="block text-xs text-muted-foreground">
              {formatMarketNumber(point.amount_cny / 1e8)} 亿元
            </span> : null}
            {point ? <span className="block text-xs text-muted-foreground">同期 {point.comparable_sessions}/20 日</span> : null}
          </TableCell>
          <TableCell className="min-w-36">{point?.leaders.map((row) => row.name).join("、") || "—"}</TableCell>
        </TableRow>)}
    </DataTable>
    <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
      <p>领涨行业按有效成分等权涨幅排序。成交额比较需要此前 20 个交易日同一分钟的有效记录。</p>
      <Button asChild variant="outline" size="sm" className="h-auto min-h-9 max-w-full whitespace-normal">
        <Link href="/market/indices/industries" prefetch={false}>查看行业收盘强弱</Link>
      </Button>
    </div>
    {data.checkpoints.some((row) => row.status === "unverified") ? <p className="text-xs text-muted-foreground">
      当前数据源未提供可核验实时行情。<ActionLink href="/data/sources">查看数据源</ActionLink>
    </p> : null}
  </ContentLayout>;
}

export function MarketObservationAgenda() {
  const checkpoints = [
    ["盘前", "查看上一交易日已确认状态", "核对新增事件", "/research/events"],
    ["10:00", "初查广度、短线情绪和领涨板块"],
    ["11:30", "复核上午行情是否延续"],
    ["14:30", "评估趋势、量价与风险变化"],
    ["盘后", "计算并确认收盘状态"],
    ["周末", "复核中期趋势、风格变化及策略表现", "策略目录", "/quant/strategies"],
  ];
  return (
    <ExpandableCard title="每日观察节奏" description="北京时间 · 盘前、盘中、盘后与周末" action="观察安排">
      <CardContent>
        <dl className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {checkpoints.map(([time, task, action, link]) => <div key={time}>
            <dt className="font-medium tabular-nums">{time}</dt>
            <dd className="grid gap-2 text-sm text-muted-foreground">
              {task}
              {link && <ActionLink className="text-foreground" href={link}>{action}</ActionLink>}
            </dd>
          </div>)}
        </dl>
      </CardContent>
    </ExpandableCard>
  );
}
