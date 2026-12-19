import { ChevronRight } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { ExpandableCard } from "@/components/layout/expandable-card";
import { WorkspaceSplit } from "@/components/layout/page-layout";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { MetricHistoryButton, type HistoryMetric, type HistorySubject } from "@/features/metrics/metric-history";
import { SignedRankList } from "@/components/visualization/signed-rank-list";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import {
  formatMarketAmount, formatTurnoverRatio, marketPriceVolumeLabels, marketVolumeLabels,
} from "./market-activity-presentation";
import type { MarketDirectionView } from "./market-direction-panel";
import { marketRangeLabel, marketV5Label } from "./market-mechanisms";
import { MarketRegimeDimensions } from "./market-regime-dimensions";
import {
  formatMarketNumber, formatMarketPercent, marketLongTermNames, marketRiskTriggerNames, marketSentimentNames, marketTone,
} from "./market-monitor-client";

type Snapshot = OpenApiSchemas["MarketEnvironmentRead"];
type State = OpenApiSchemas["MarketEnvironmentStateRead"];
type Activity = OpenApiSchemas["MarketActivityRead"];
type Risk = OpenApiSchemas["MarketRiskRead"];
type Sentiment = OpenApiSchemas["MarketSentimentRead"];
type Metric = { label: string; value: string; change?: number | null; key?: string; unit?: HistoryMetric["unit"]; scope?: HistorySubject["scope"]; subject?: HistorySubject };

const percentage = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const ratio = (value?: number | null) => value == null ? "—" : percentage.format(value);
const number = (value?: number | null) => formatMarketNumber(value ?? null);
const signed = (value?: number | null) => formatMarketPercent(value ?? null);
const perDay = (value?: number | null) => value == null ? "—" : `${signed(value)}/日`;
const points = (value?: number | null) => value == null ? "—" : `${formatMarketNumber(value * 100, true)} 个百分点`;

const riskNames = { low: "低风险", normal: "正常风险", high: "高风险", veto: "风险否决", unknown: "风险待核验" };

export function MarketCloseSummary({ state, regime, day, status, activity, sentiment, risk, onViewTrend, overviewChart, benchmarks }: {
  state: State;
  regime?: Snapshot["regime_v5"];
  day: string;
  status: Snapshot["status"];
  activity?: Activity;
  sentiment?: Sentiment;
  risk?: Risk;
  onViewTrend?: (view: MarketDirectionView) => void;
  overviewChart?: ReactNode;
  benchmarks?: ReactNode;
}) {
  const evidence = state.evidence;
  const turnover = closePoint(activity, day);
  const counts = closePoint(sentiment, day)?.groups.all;
  const riskPoint = closePoint(risk, day);
  const leader = evidence.leaders[0];
  const leaderSubject: HistorySubject | undefined = leader
    ? { scope: "sector", symbol: leader.symbol, name: leader.name, asOf: day } : undefined;
  const closeRisk = regime?.dimensions?.risk ?? state.risk;
  const level = closeRisk === "veto" || state.transition?.risk_override || riskPoint?.status === "veto"
    ? "veto" : closeRisk === "high" || riskPoint?.status === "review" ? "high"
      : riskPoint?.status === "insufficient" ? "unknown" : closeRisk;
  const hasDimensions = Boolean(regime?.dimensions);
  const indicatorsTitle = hasDimensions ? "market-supplement-title" : "market-dimensions-title";
  const riskReasons = [...new Set([...state.risk_triggers, ...(riskPoint?.triggers ?? [])])]
    .map(trigger => marketRiskTriggerNames[trigger]).filter(Boolean);
  const indicators = <section aria-label={hasDimensions ? "补充指标" : undefined} aria-labelledby={hasDimensions ? undefined : indicatorsTitle} className="grid min-w-0 gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {!hasDimensions && <h3 id={indicatorsTitle} className="text-sm font-semibold sm:col-span-2 xl:col-span-4">收盘观察指标</h3>}
      {!hasDimensions ? <><MetricGroup title="趋势方向" href="#market-direction-title" onClick={() => onViewTrend?.("direction")}
        context={"全市场等权 · " + marketLongTermNames[state.long_term]} metrics={[
        { label: "5 日斜率", key: "trend5", unit: "percent", value: perDay(evidence.slope5), change: evidence.slope5 },
        { label: "20 日斜率", key: "trend20", unit: "percent", value: perDay(evidence.slope20), change: evidence.slope20 },
        { label: "60 日斜率", key: "trend60", unit: "percent", value: perDay(evidence.slope60), change: evidence.slope60 },
        { label: "20 日均线", key: "ma20", unit: "number", value: number(evidence.ma20) },
        { label: "60 日均线", key: "ma60", unit: "number", value: number(evidence.ma60) },
      ]} />
      <MetricGroup title="趋势质量" href="#market-direction-title" onClick={() => onViewTrend?.("quality")} context="全市场等权" metrics={[
        { label: "20 日拟合优度 R²", key: "r2", unit: "number", value: number(evidence.r2_20) },
        { label: "20 日效率比 ER", key: "efficiency20", unit: "number", value: number(evidence.er20) },
        { label: "趋势加速度", key: "acceleration", unit: "points", value: perDay(evidence.acc), change: evidence.acc },
      ]} />
      <MetricGroup title="市场广度" href="#market-breadth-title" metrics={[
        { label: "20 日均线广度 B20", key: "breadth20", unit: "percent", value: ratio(evidence.breadth20) },
        { label: "60 日均线广度 B60", key: "breadth60", unit: "percent", value: ratio(evidence.breadth60) },
        { label: "5 日平均上涨占比 AR5", key: "advance5", unit: "percent", value: ratio(evidence.advance_ratio5) },
        { label: "B20 近 5 日变化", key: "breadthChange5", unit: "points", value: points(evidence.breadth_change5), change: evidence.breadth_change5 },
      ]} /></> : null}
      <MetricGroup title="市场活跃度" href="#market-activity-title"
        context={turnover?.volume_band ? marketVolumeLabels[turnover.volume_band] : undefined} metrics={[
          { label: "全市场成交额", key: "amount", unit: "amount", value: formatMarketAmount(turnover?.amount_cny) },
          { label: "成交额比率 VR20", key: "vr20", unit: "number", value: formatTurnoverRatio(turnover ? turnover.vr20 : evidence.vr20) },
          { label: "VR20 历史分位", key: "vr20Percentile", unit: "percent", value: ratio(turnover?.vr20_percentile_60) },
          { label: "量价关系", value: turnover?.price_volume ? marketPriceVolumeLabels[turnover.price_volume] : "—" },
        ]} />
      <MetricGroup title="板块结构" href="/market/indices/industries" className="xl:col-span-2"
        context={leader?.name ?? (state.missing.includes("structure") ? "行业证据待齐" : "暂无已确认主线")}
        metrics={[
          { label: "近 20 日较等权超额", subject: leaderSubject, key: "relativeEqual20", unit: "points", value: points(leader?.relative20), change: leader?.relative20 },
          { label: "行业 20 日均线广度 B20", subject: leaderSubject, key: "aboveMa20", unit: "percent", value: ratio(leader?.above_ma20) },
          { label: "10 日强势持续率", subject: leaderSubject ? { ...leaderSubject, scope: "rotation" } : undefined, key: "persistence", unit: "percent", value: ratio(leader?.top5_persistence) },
        ]}>
        {evidence.leaders.length > 1 ? <div className="mt-2 border-t pt-2">
          <p className="text-xs font-medium text-muted-foreground">走强行业 · 近 20 日较等权超额</p>
          <SignedRankList label="走强行业近 20 日较等权超额" items={evidence.leaders.map((row) => ({
            id: row.symbol, name: row.name, value: row.relative20,
            display: <MetricHistoryButton subject={{ scope: "sector", symbol: row.symbol, name: row.name, asOf: day }}
              metric={{ key: "relativeEqual20", label: "20 日较等权超额", unit: "points" }}>
              {row.relative20 == null ? "—" : `${formatMarketNumber(row.relative20 * 100, true)} 个百分点`}
            </MetricHistoryButton>,
          }))} />
        </div> : !leader && evidence.repair_sectors?.length ? <p className="mt-1 text-xs text-muted-foreground">
          修复观察 · {evidence.repair_sectors.slice(0, 3).join("、")}
        </p> : null}
      </MetricGroup>
      <MetricGroup title="市场情绪" href="#market-sentiment-title" context={state.sentiment ? marketSentimentNames[state.sentiment] : undefined} metrics={[
        { label: "昨日涨停溢价", key: "premium", unit: "percent", scope: "sentiment", value: signed(evidence.premium), change: evidence.premium },
        { label: "连板晋级率", key: "promotion_ratio", unit: "percent", scope: "sentiment", value: ratio(counts?.promotion_ratio) },
        { label: "炸板率", key: "failure_ratio", unit: "percent", scope: "sentiment", value: ratio(counts?.failure_ratio) },
      ]}>
        <Button asChild variant="outline" size="sm" className="mt-2 h-auto min-h-9 max-w-full whitespace-normal">
          <Link href={`/market/instruments?board=limit_up&day=${encodeURIComponent(day)}#dashboard`} prefetch={false}>
            查看同日涨停榜<ChevronRight aria-hidden="true" />
          </Link>
        </Button>
      </MetricGroup>
      {!hasDimensions ? <MetricGroup title="市场风险" href="#market-risk-title" context={riskNames[level]} metrics={[
        { label: "宽基 60 日最大回撤", key: "maximumDrawdown60", unit: "percent", value: signed(riskPoint?.index.maximum_drawdown60), change: riskPoint?.index.maximum_drawdown60 },
        { label: "宽基 20 日波动率", key: "volatility20", unit: "percent", value: ratio(riskPoint?.index.volatility20) },
        { label: "跌停比例", key: "limitDown", unit: "percent", value: ratio(riskPoint?.stocks.limit_down_ratio) },
      ]} /> : null}
    </section>;
  return <>
    <WorkspaceSplit columns="balanced" className="items-stretch">
      <MarketRegimeSummary state={state} regime={regime} day={day} status={status} risk={level} riskReasons={riskReasons} />
      {overviewChart}
    </WorkspaceSplit>
    {regime?.dimensions ? <MarketRegimeDimensions regime={regime} tradeDate={day} risk={level} compact /> : null}
    {benchmarks}
    {hasDimensions ? <ExpandableCard title="收盘补充观察" action="补充指标"
      description="查看成交活跃度、板块结构和短线情绪的明细。">
      <CardContent>{indicators}</CardContent>
    </ExpandableCard> : indicators}
  </>;
}

function closePoint<T extends { trade_date: string }>(data: {
  status: string; target_date?: string | null; rows: readonly T[];
} | undefined, day: string): T | undefined {
  return data?.target_date === day && (data.status === "ok" || data.status === "incomplete")
    ? data.rows.find(row => row.trade_date === day) : undefined;
}

function MetricGroup({ title, href, context, metrics, onClick, children, className }: {
  title: string;
  href: string;
  context?: string;
  metrics: readonly Metric[];
  onClick?: () => void;
  children?: ReactNode;
  className?: string;
}) {
  return <Card className={cn("min-w-0 shadow-none", className)}>
    <CardHeader className="flex-row flex-wrap items-center justify-between gap-x-2 gap-y-1 px-3 py-2">
      <CardTitle asChild className="text-sm">
        <h4><Button asChild variant="ghost" size="sm" className="-ml-2 h-7 gap-1 px-2 font-semibold">
          {href.startsWith("#")
            ? <a href={href} onClick={onClick}>{title}<ChevronRight aria-hidden="true" /></a>
            : <Link href={href} prefetch={false} onClick={onClick}>{title}<ChevronRight aria-hidden="true" /></Link>}
        </Button></h4>
      </CardTitle>
      {context ? <p className="min-w-0 text-xs text-muted-foreground">{context}</p> : null}
    </CardHeader>
    <CardContent className="px-3 pb-3 pt-0">
      <dl className="grid grid-cols-[repeat(auto-fit,minmax(6rem,1fr))] gap-x-3 gap-y-2">
        {metrics.map(({ label, value, change, key, unit, scope, subject }) => <div key={label} className="min-w-0">
          <dt className="text-xs text-muted-foreground">{label}</dt>
          <dd className={`text-sm font-semibold tabular-nums ${change == null ? "" : marketTone(change)}`}>{key && unit ? <MetricHistoryButton subject={subject ?? (value === "—" ? undefined : { scope: scope ?? "market", symbol: "all", name: "A 股市场" })}
            metric={{ key, label, unit }}>{value}</MetricHistoryButton> : value}</dd>
        </div>)}
      </dl>
      {children}
    </CardContent>
  </Card>;
}

function MarketRegimeSummary({ state, regime, day, status, risk, riskReasons }: {
  state: State; regime?: Snapshot["regime_v5"]; day: string; status: Snapshot["status"];
  risk: State["risk"]; riskReasons: readonly string[];
}) {
  const riskRestricted = risk === "veto" || risk === "high" || risk === "unknown";
  const freshness = status === "unavailable" ? "刷新失败 · 上次快照" : status === "loading" ? "收盘快照待刷新"
    : status === "incomplete" ? "收盘证据待齐" : null;
  const headline = risk === "veto" ? marketV5Label("M6") : regime ? marketV5Label(regime.market)
    : state.range_state ? marketRangeLabel(state.range_state) : marketV5Label(state.market);
  return <section aria-labelledby="market-regime-title" className="min-w-0">
    <Card className={cn("h-full border-l-2 shadow-none", risk === "veto" ? "border-l-danger" : riskRestricted ? "border-l-warning" : "border-l-primary")}>
      <CardHeader className="flex-row flex-wrap items-start justify-between gap-2 px-4 py-3">
        <div className="grid gap-1">
          <CardTitle asChild className="text-sm"><h3 id="market-regime-title">市场状态与风险</h3></CardTitle>
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <p className="text-xl font-semibold tracking-tight">{headline}</p>
            <time dateTime={day} className="text-xs text-muted-foreground">{day} 收盘</time>
            {freshness ? <Badge variant="outline">{freshness}</Badge> : null}
          </div>
        </div>
        <Button asChild variant="ghost" size="sm" className="h-7 px-2">
          {riskRestricted ? <a href="#market-risk-title">查看风险依据<ChevronRight aria-hidden="true" /></a>
            : <Link href="/quant/routing">查看策略路由<ChevronRight aria-hidden="true" /></Link>}
        </Button>
      </CardHeader>
      <CardContent className="grid content-start gap-3 px-4 pb-4 pt-0">
        <div><Badge variant={risk === "veto" ? "destructive" : "outline"}>{riskNames[risk]}</Badge></div>
        {riskReasons.length ? <p className="text-sm text-muted-foreground">{riskReasons.join("、")}</p> : null}
      </CardContent>
    </Card>
  </section>;
}
