"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { marketSentimentNames, readMarketEnvironment, readMarketSentiment } from "@/features/market/market-monitor-client";
import type { StrategyResearchRoute } from "@/lib/api/strategy-versions";
import type { StrategyWatchCode } from "@/lib/api/strategy-watch";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type Regime = NonNullable<OpenApiSchemas["MarketEnvironmentRead"]["regime_v5"]>;
type Metric = [string, number | null | undefined, "percent" | "number"];
const fitLabels = { priority: "优先研究", observe: "条件观察", pause: "暂停新增" };
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });

export function formatBoardValue(value: number | null | undefined, unit: Metric[2] = "number") {
  return value == null ? "—" : (unit === "percent" ? percent : number).format(value);
}

function marketMetrics(code: StrategyWatchCode, regime: Regime): Metric[] {
  const { measurements: m, rotation: r } = regime;
  const breadth: Metric = ["高于 20 日均线比例", m.breadth[20]?.ratio, "percent"];
  const retention: Metric = ["强势行业留存", r.top_k_retention, "percent"];
  const trend: Metric = ["市场 20 日趋势折算日变化", m.trend_rate20, "percent"];
  const dispersion: Metric = ["行业收益离散度", r.dispersion20, "percent"];
  if (code.startsWith("B")) return [retention, dispersion, ["行业排名相关", r.rank_spearman, "number"], ["上涨行业占比", r.positive_ratio, "percent"]];
  if (code.startsWith("C")) return [breadth, retention, trend, ["市场趋势拟合度", m.r2_20, "number"]];
  if (code.startsWith("D")) return [
    ["60 日市场回撤", m.drawdown60, "percent"], ["回撤历史分位", m.drawdown_percentile, "percent"],
    ["创新低比例 5 日变化", m.new_low_change5, "percent"], ["广度 5 日变化", m.breadth_change5, "percent"],
  ];
  if (code.startsWith("E")) return [trend, dispersion, ["波动历史分位", m.volatility_percentile, "percent"], ["跌停比例", m.limit_down_ratio, "percent"]];
  return [trend, breadth, dispersion, ["市场隔夜收益", m.benchmark_overnight_return, "percent"]];
}

export function BoardMetrics({ metrics }: { metrics: Metric[] }) {
  return <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4">
    {metrics.map(([label, value, unit]) => <div key={label}>
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="mt-1 font-medium tabular-nums">{formatBoardValue(value, unit)}</dd>
    </div>)}
  </dl>;
}

export function StrategyBoardMarket({ code, token, owner, route }: {
  code: StrategyWatchCode; token: string; owner: string; route?: StrategyResearchRoute;
}) {
  const sentimentBoard = code.startsWith("F");
  const environment = useQuery({
    queryKey: ["strategy-board-market", owner, "environment"],
    queryFn: ({ signal }) => readMarketEnvironment(token, signal),
    staleTime: 60_000,
  });
  const sentiment = useQuery({
    queryKey: ["strategy-board-market", owner, "sentiment"],
    queryFn: ({ signal }) => readMarketSentiment(token, signal),
    enabled: sentimentBoard,
    staleTime: 60_000,
  });
  const regime = environment.data?.regime_v5;
  const definition = route?.definitions.find((item) => item.code === code);
  const fit = definition && route?.matrix?.find((item) => item.market === route.market)?.permissions[definition.family];
  const group = sentiment.data?.rows.at(-1);
  const counts = group?.groups.all;
  const rankings = code.startsWith("B") || code.startsWith("C") || code === "D2";
  const sectors = rankings ? [...(regime?.sectors ?? [])]
    .sort((left, right) => {
      if (code === "D2" && left.labels.includes("M4") !== right.labels.includes("M4")) {
        return Number(right.labels.includes("M4")) - Number(left.labels.includes("M4"));
      }
      return (right.relative_log_return20 ?? -Infinity) - (left.relative_log_return20 ?? -Infinity);
    }).slice(0, 8) : [];
  const versions = route?.versions.filter((item) => item.scope?.sub_strategy === code);
  return <Card>
    <CardHeader>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <CardTitle asChild><h2>市场与策略条件</h2></CardTitle>
        <Button asChild variant="outline" size="sm"><Link href="/quant/routing">查看完整策略路由</Link></Button>
      </div>
      <CardDescription>{sentimentBoard ? "市场情绪及昨日活跃股反馈" : "最近可用的收盘市场状态"}</CardDescription>
    </CardHeader>
    <CardContent className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Badge variant="outline">{route?.market ?? regime?.market ?? "状态待确认"}</Badge>
        {fit ? <Badge variant="outline">{fitLabels[fit]}</Badge> : null}
        {route?.mode === "cash" ? <Badge variant="secondary">现金观察</Badge> : null}
        {environment.data?.trade_date ? <span className="text-muted-foreground">市场收盘 {environment.data.trade_date}</span> : null}
        {versions?.length ? <span className="text-muted-foreground">{versions.length} 个本人复核版本</span> : null}
      </div>
      {sentimentBoard ? (
        sentiment.isPending ? <LoadingState>正在读取情绪指标</LoadingState>
          : sentiment.isError ? <ApiErrorAlert error={sentiment.error} onRetry={() => void sentiment.refetch()} />
          : counts ? <>
            <p className="text-sm text-muted-foreground">{group.trade_date} 情绪观测
              {group.phase ? ` · ${marketSentimentNames[group.phase.state]}` : ""}
              {sentiment.data.status === "incomplete" ? " · 数据覆盖不完整" : ""}</p>
            <BoardMetrics metrics={[
              ["涨停家数", counts.sealed, "number"], ["炸板率", counts.failure_ratio, "percent"],
              ["连板晋级率", counts.promotion_ratio, "percent"], ["昨日涨停股后续平均收益", counts.sealed_return?.mean, "percent"],
            ]} />
          </> : <EmptyState title="暂无可用情绪指标"><Link href="/market/overview" className="underline">查看行情与覆盖情况</Link></EmptyState>
      ) : (
        environment.isPending ? <LoadingState>正在读取市场指标</LoadingState>
          : environment.isError ? <ApiErrorAlert error={environment.error} onRetry={() => void environment.refetch()} />
          : regime ? <BoardMetrics metrics={marketMetrics(code, regime)} />
          : <EmptyState title="暂无可用的收盘市场指标"><Link href="/market/overview" className="underline">查看行情与覆盖情况</Link></EmptyState>
      )}
      {sectors.length ? <Table aria-label="行业观察">
        <TableHeader><TableRow><TableHead>行业</TableHead><TableHead>市场标签</TableHead>
          <TableHead>20 日绝对收益</TableHead><TableHead>20 日相对对数收益</TableHead></TableRow></TableHeader>
        <TableBody>{sectors.map((row) => <TableRow key={row.symbol}>
          <TableCell>{row.name}</TableCell><TableCell>{row.labels.join("、") || "—"}</TableCell>
          <TableCell className="tabular-nums">{formatBoardValue(row.absolute_return20, "percent")}</TableCell>
          <TableCell className="tabular-nums">{formatBoardValue(row.relative_log_return20, "percent")}</TableCell>
        </TableRow>)}</TableBody>
      </Table> : null}
    </CardContent>
  </Card>;
}
