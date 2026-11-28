import { ChevronRight } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import {
  formatMarketAmount, formatTurnoverRatio, marketPriceVolumeLabels, marketVolumeLabels,
} from "./market-activity-presentation";
import type { MarketDirectionView } from "./market-direction-panel";
import {
  formatMarketNumber, formatMarketPercent, marketLongTermNames, marketRiskTriggerNames, marketSentimentNames, marketTone,
} from "./market-monitor-client";

type Snapshot = OpenApiSchemas["MarketEnvironmentRead"];
type State = OpenApiSchemas["MarketEnvironmentStateRead"];
type Activity = OpenApiSchemas["MarketActivityRead"];
type Risk = OpenApiSchemas["MarketRiskRead"];
type Sentiment = OpenApiSchemas["MarketSentimentRead"];
type Strategy = State["route"]["allowed"][number];
type Metric = { label: string; value: string; change?: number | null };

const percentage = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const ratio = (value?: number | null) => value == null ? "—" : percentage.format(value);
const number = (value?: number | null) => formatMarketNumber(value ?? null);
const signed = (value?: number | null) => formatMarketPercent(value ?? null);
const perDay = (value?: number | null) => value == null ? "—" : `${signed(value)}/日`;
const points = (value?: number | null) => value == null ? "—" : `${formatMarketNumber(value * 100, true)} 个百分点`;

const research: Record<Strategy, { name: string; condition: string; invalidates: string }> = {
  A: { name: "趋势延续", condition: "多周期上涨、广度扩张", invalidates: "中期趋势走弱或广度快速收缩" },
  B: { name: "主升浪", condition: "主线清晰、动量加速", invalidates: "主线内部广度、相对强度或持续率转弱" },
  C: { name: "超跌反弹", condition: "长期下跌、短期修复", invalidates: "广度修复逆转或指数再创新低" },
  D: { name: "短线情绪溢价", condition: "情绪发酵、接力顺畅", invalidates: "涨停溢价下降、晋级走弱或炸板增加" },
  E: { name: "事件重新定价", condition: "新事件改变预期", invalidates: "事件证据被证伪或预期差消失" },
};
const riskNames = { low: "低风险", normal: "正常风险", high: "高风险", veto: "风险否决", unknown: "风险待核验" };
const marketNames: Record<State["market"], string> = {
  M0: "未知或混合", M1: "普涨牛市", M2: "结构性牛市",
  M3: "震荡市场", M4: "阶段性反弹", M5: "持续下跌",
};
const rangeNames = { M3a: "活跃震荡", M3b: "缩量震荡", M3c: "高波动震荡" };

export function MarketCloseSummary({ state, day, status, activity, sentiment, risk, onViewTrend, overviewChart, benchmarks }: {
  state: State;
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
  const level = state.risk === "veto" || state.route.mode === "blocked" || state.transition?.risk_override || riskPoint?.status === "veto"
    ? "veto" : state.risk === "high" || riskPoint?.status === "review" ? "high"
      : riskPoint?.status === "insufficient" ? "unknown" : state.risk;
  const riskReasons = [...new Set([...state.risk_triggers, ...(riskPoint?.triggers ?? [])])]
    .map(trigger => marketRiskTriggerNames[trigger]).filter(Boolean);
  return <>
    <div className="grid min-w-0 items-stretch gap-3 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <MarketRegimeSummary state={state} day={day} status={status} risk={level} riskReasons={riskReasons} />
      {overviewChart}
    </div>
    {benchmarks}
    <section aria-labelledby="market-dimensions-title" className="grid min-w-0 gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <h3 id="market-dimensions-title" className="text-sm font-semibold sm:col-span-2 xl:col-span-4">七个市场维度</h3>
      <MetricGroup title="趋势方向" href="#market-direction-title" onClick={() => onViewTrend?.("direction")}
        context={"全市场等权 · " + marketLongTermNames[state.long_term]} metrics={[
        { label: "Slope5", value: perDay(evidence.slope5), change: evidence.slope5 },
        { label: "Slope20", value: perDay(evidence.slope20), change: evidence.slope20 },
        { label: "Slope60", value: perDay(evidence.slope60), change: evidence.slope60 },
        { label: "MA20", value: number(evidence.ma20) },
        { label: "MA60", value: number(evidence.ma60) },
      ]} />
      <MetricGroup title="趋势质量" href="#market-direction-title" onClick={() => onViewTrend?.("quality")} context="全市场等权" metrics={[
        { label: "R²20", value: number(evidence.r2_20) },
        { label: "ER20", value: number(evidence.er20) },
        { label: "ACC", value: perDay(evidence.acc), change: evidence.acc },
      ]} />
      <MetricGroup title="市场广度" href="#market-breadth-title" metrics={[
        { label: "B20", value: ratio(evidence.breadth20) },
        { label: "B60", value: ratio(evidence.breadth60) },
        { label: "AR5", value: ratio(evidence.advance_ratio5) },
        { label: "B20 近 5 日变化", value: points(evidence.breadth_change5), change: evidence.breadth_change5 },
      ]} />
      <MetricGroup title="市场活跃度" href="#market-activity-title"
        context={turnover?.volume_band ? marketVolumeLabels[turnover.volume_band] : undefined} metrics={[
          { label: "全市场成交额", value: formatMarketAmount(turnover?.amount_cny) },
          { label: "成交额比率 VR20", value: formatTurnoverRatio(turnover ? turnover.vr20 : evidence.vr20) },
          { label: "VR20 历史分位", value: ratio(turnover?.vr20_percentile_60) },
          { label: "量价关系", value: turnover?.price_volume ? marketPriceVolumeLabels[turnover.price_volume] : "—" },
        ]} />
      <MetricGroup title="板块结构" href="/market/indices#market-structure" className="xl:col-span-2"
        context={leader?.name ?? (state.missing.includes("structure") ? "行业证据待齐" : "暂无已确认主线")}
        metrics={[
          { label: "近 20 日较等权超额", value: points(leader?.relative20), change: leader?.relative20 },
          { label: "行业 B20", value: ratio(leader?.above_ma20) },
          { label: "10 日强势持续率", value: ratio(leader?.top5_persistence) },
        ]}>
        {evidence.leaders.length > 1 ? <p className="mt-2 text-xs text-muted-foreground">
          其他走强行业 · {evidence.leaders.slice(1).map(row => row.name).join("、")}
        </p> : !leader && evidence.repair_sectors?.length ? <p className="mt-1 text-xs text-muted-foreground">
          修复观察 · {evidence.repair_sectors.slice(0, 3).join("、")}
        </p> : null}
      </MetricGroup>
      <MetricGroup title="市场情绪" href="#market-sentiment-title" context={state.sentiment ? marketSentimentNames[state.sentiment] : undefined} metrics={[
        { label: "昨日涨停溢价", value: signed(evidence.premium), change: evidence.premium },
        { label: "连板晋级率", value: ratio(counts?.promotion_ratio) },
        { label: "炸板率", value: ratio(counts?.failure_ratio) },
      ]}>
        <Button asChild variant="link" size="sm" className="mt-2 h-auto p-0 text-xs">
          <Link href={`/market/instruments?board=limit_up&day=${encodeURIComponent(day)}#dashboard`} prefetch={false}>
            查看同日涨停榜<ChevronRight aria-hidden="true" />
          </Link>
        </Button>
      </MetricGroup>
      <MetricGroup title="市场风险" href="#market-risk-title" context={riskNames[level]} metrics={[
        { label: "宽基 60 日最大回撤", value: signed(riskPoint?.index.maximum_drawdown60), change: riskPoint?.index.maximum_drawdown60 },
        { label: "宽基 20 日波动率", value: ratio(riskPoint?.index.volatility20) },
        { label: "跌停比例", value: ratio(riskPoint?.stocks.limit_down_ratio) },
      ]} />
    </section>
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
        {metrics.map(({ label, value, change }) => <div key={label} className="min-w-0">
          <dt className="text-xs text-muted-foreground">{label}</dt>
          <dd className={`text-sm font-semibold tabular-nums ${change == null ? "" : marketTone(change)}`}>{value}</dd>
        </div>)}
      </dl>
      {children}
    </CardContent>
  </Card>;
}

function MarketRegimeSummary({ state, day, status, risk, riskReasons }: {
  state: State; day: string; status: Snapshot["status"]; risk: State["risk"]; riskReasons: readonly string[];
}) {
  const ready = status === "ok" || status === "incomplete";
  const eligible = ready && state.route.mode === "research" && (risk === "low" || risk === "normal")
    ? state.route.allowed : [];
  const pause = risk === "veto" ? "风险否决，保持观察"
    : !ready ? "收盘快照待核验，保持观察"
    : risk === "high" ? "风险偏高，保持观察"
    : risk === "unknown" ? "风险证据待齐，保持观察"
    : state.route.mode === "review" ? "等待风险复核，保持观察"
    : state.transition?.reason === "confirming" ? "候选状态待确认，保持观察"
    : state.route.mode === "pending" ? "研究证据待齐，保持观察"
    : "暂无通过条件的策略，保持观察";
  const riskRestricted = risk === "veto" || risk === "high" || risk === "unknown" || state.route.mode === "review";
  const freshness = status === "unavailable" ? "刷新失败 · 上次快照" : status === "loading" ? "收盘快照待刷新"
    : status === "incomplete" ? "收盘证据待齐" : null;
  const regime = state.range_state ? rangeNames[state.range_state] : marketNames[state.market];
  return <section aria-labelledby="market-regime-title" className="min-w-0">
    <Card className={cn("h-full border-l-2 shadow-none", risk === "veto" ? "border-l-danger" : riskRestricted ? "border-l-warning" : "border-l-primary")}>
      <CardHeader className="flex-row flex-wrap items-start justify-between gap-2 px-4 py-3">
        <div className="grid gap-1">
          <CardTitle asChild className="text-sm"><h3 id="market-regime-title">综合状态与策略路由</h3></CardTitle>
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <p className="text-xl font-semibold tracking-tight">{state.range_state ?? state.market} {regime}</p>
            <time dateTime={day} className="text-xs text-muted-foreground">{day} 收盘</time>
            {freshness ? <Badge variant="outline">{freshness}</Badge> : null}
          </div>
        </div>
        <Button asChild variant="ghost" size="sm" className="h-7 px-2">
          <a href={riskRestricted ? "#market-risk-title" : eligible.length ? "#market-opportunity-title" : "#market-state-title"}>
            {riskRestricted ? "查看风险依据" : "查看路由依据"}<ChevronRight aria-hidden="true" />
          </a>
        </Button>
      </CardHeader>
      <CardContent className="grid content-start gap-3 px-4 pb-4 pt-0">
        <div aria-live="polite">{eligible.length ? <Badge variant="secondary">优先研究</Badge> :
          <Badge variant={risk === "veto" ? "destructive" : "outline"}>{pause}</Badge>}</div>
        {eligible.length ? <ul className="grid gap-x-4 gap-y-2 sm:grid-cols-2 lg:grid-cols-3">
          {eligible.map(code => <li key={code} className="grid min-w-0 gap-0.5 text-sm">
            <span className="font-semibold">{code} · {research[code].name}</span>
            <span className="text-xs text-muted-foreground">失效复核 · {research[code].invalidates}</span>
          </li>)}
        </ul> : null}
        {!eligible.length && riskReasons.length ? <p className="text-sm text-muted-foreground">{riskReasons.join("、")}</p> : null}
        <details className="text-xs text-muted-foreground">
          <summary className="cursor-pointer">市场条件与研究主题</summary>
          <dl className="mt-2 grid gap-x-4 gap-y-1 sm:grid-cols-2 lg:grid-cols-3">
            {Object.values(research).map(item => <div key={item.name} className="flex flex-wrap gap-x-2">
              <dt className="font-medium text-foreground">{item.name}</dt><dd>{item.condition}</dd>
            </div>)}
            <div className="flex flex-wrap gap-x-2"><dt className="font-medium text-foreground">观察</dt><dd>趋势混乱或风险偏高</dd></div>
          </dl>
        </details>
      </CardContent>
    </Card>
  </section>;
}
