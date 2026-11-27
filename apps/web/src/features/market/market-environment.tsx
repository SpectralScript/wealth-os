"use client";

import { useQuery } from "@tanstack/react-query";
import { ChartCandlestick, ChevronRight, RefreshCw } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { marketWorkspaces } from "@/components/layout/main-navigation";
import { PageStack } from "@/components/layout/page-layout";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useSession } from "@/features/auth/session-context";
import { cn } from "@/lib/utils";

import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import { MarketActivityPanel } from "./market-activity-panel";
import { MarketBreadthPanel } from "./market-breadth-panel";
import { MarketDailyDashboard } from "./market-daily-dashboard";
import { MarketDirectionPanel, type MarketDirectionView } from "./market-direction-panel";
import { MarketEnvironmentState } from "./market-environment-state";
import { MarketOpportunityPanel } from "./market-opportunity-panel";
import { MarketRiskPanel } from "./market-risk-panel";
import { MarketSentimentPanel } from "./market-sentiment-panel";
import {
  formatMarketNumber, formatMarketPercent, marketChange, marketTone,
  readMarketActivity, readMarketBreadth, readMarketDirection, readMarketEnvironment, readMarketEqualWeight, readMarketOverview,
  readMarketRisk, readMarketSentiment, type MarketBenchmark,
} from "./market-monitor-client";
import { PublicMarketPanel } from "./public-market-panel";

const REFRESH = 300_000;

function SeriesTrend({ values, className, wide = false }: { values: number[]; className?: string; wide?: boolean }) {
  if (values.length < 2) return null;
  const min = Math.min(...values);
  const span = Math.max(...values) - min;
  const coordinates = values.map((value, i) => (
    `${i * 92 / (values.length - 1) + 2},${span === 0 ? 16 : 28 - (value - min) * 24 / span}`
  )).join(" ");
  return <svg aria-hidden="true" viewBox="0 0 96 32" preserveAspectRatio={wide ? "none" : undefined} className={cn("h-8 w-24 max-w-full", className)}>
    <polyline points={coordinates} stroke="currentColor" strokeWidth="1.5" vectorEffect="non-scaling-stroke" strokeLinejoin="round" fill="none" />
  </svg>;
}

function statusText(item: MarketBenchmark) {
  switch (item.status) {
    case "delayed": return `${item.source} · 延迟`;
    case "empty": return "暂无行情";
    case "unavailable": return `${item.source} 暂不可用`;
    case "unconfigured": return "待配置数据源";
    default: return item.source;
  }
}

export function MarketEnvironment() {
  const { accessToken, user } = useSession();
  const details = useInstrumentMarketDialog();
  const [directionView, setDirectionView] = useState<MarketDirectionView>("direction");
  const environment = useQuery({
    queryKey: ["market-monitor-environment", user?.id],
    queryFn: ({ signal }) => readMarketEnvironment(accessToken!, signal),
    enabled: Boolean(accessToken), staleTime: 20_000, retry: false,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "loading" ? 3_000 : status === "incomplete" ? 25_000 : 30_000;
    },
  });
  const overview = useQuery({
    queryKey: ["market-monitor-overview", user?.id],
    queryFn: ({ signal }) => readMarketOverview(accessToken!, signal),
    enabled: Boolean(accessToken), staleTime: 60_000, refetchInterval: REFRESH, retry: false,
  });
  const equal = useQuery({
    queryKey: ["market-monitor-equal", user?.id],
    queryFn: ({ signal }) => readMarketEqualWeight(accessToken!, signal),
    enabled: Boolean(accessToken), staleTime: 20_000, retry: false,
    refetchInterval: (query) => query.state.data?.status === "loading" ? 2_000 : REFRESH,
  });
  const breadth = useQuery({
    queryKey: ["market-monitor-breadth", user?.id],
    queryFn: ({ signal }) => readMarketBreadth(accessToken!, signal),
    enabled: Boolean(accessToken), staleTime: 20_000, retry: false,
    refetchInterval: (query) => query.state.data?.status === "loading" ? 3_000 : REFRESH,
  });
  const direction = useQuery({
    queryKey: ["market-monitor-direction", user?.id],
    queryFn: ({ signal }) => readMarketDirection(accessToken!, signal),
    enabled: Boolean(accessToken), staleTime: 20_000, retry: false,
    refetchInterval: (query) => query.state.data?.status === "loading" ? 3_000 :
      breadth.data?.status === "loading" ? 10_000 : REFRESH,
  });
  const activity = useQuery({
    queryKey: ["market-monitor-activity", user?.id],
    queryFn: ({ signal }) => readMarketActivity(accessToken!, signal),
    enabled: Boolean(accessToken), staleTime: 20_000, retry: false,
    refetchInterval: (query) => query.state.data?.status === "loading" ||
      query.state.data?.industry_status === "loading" ? 4_000 : REFRESH,
  });
  const sentiment = useQuery({
    queryKey: ["market-monitor-sentiment", user?.id],
    queryFn: ({ signal }) => readMarketSentiment(accessToken!, signal),
    enabled: Boolean(accessToken), staleTime: 20_000, retry: false,
    refetchInterval: (query) => query.state.data?.status === "loading" ? 4_000 : REFRESH,
  });
  const risk = useQuery({
    queryKey: ["market-monitor-risk", user?.id],
    queryFn: ({ signal }) => readMarketRisk(accessToken!, signal),
    enabled: Boolean(accessToken), staleTime: 20_000, retry: false,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "loading" || status === "incomplete" ? 30_000 : REFRESH;
    },
  });
  const items = overview.data?.items ?? [];
  const market = items.filter((item) => item.group === "market");
  const equalToday = equal.data?.rows.at(-1);
  const equalPending = equal.isPending || equal.data?.status === "loading";
  const sourceMissing = items.length > 0 && items.every((item) => item.status === "unconfigured" || item.symbol === "881001.WI");
  const refresh = () => {
    void overview.refetch(); void equal.refetch(); void breadth.refetch(); void direction.refetch(); void activity.refetch();
    void sentiment.refetch(); void risk.refetch(); void environment.refetch();
  };
  const open = (item: MarketBenchmark) => details?.open({ kind: "index", symbol: item.symbol, name: item.name });

  return (
    <PageStack className="gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
          <h1 className="text-2xl font-semibold tracking-tight">市场环境</h1>
          <span className="text-sm text-muted-foreground">
            {overview.data?.trade_date ? `A 股日线 · ${overview.data.trade_date} 收盘` : "A 股日线 · 盘后更新"}
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button asChild variant="outline" size="sm"><Link href="/market/validation" prefetch={false}>科学验证</Link></Button>
          <Button asChild variant="outline" size="sm"><Link href={marketWorkspaces.indices.href}>指数与板块</Link></Button>
          <Button asChild variant="outline" size="sm"><Link href={marketWorkspaces.instruments.href}>个股与基金</Link></Button>
          <Button variant="outline" size="sm" onClick={refresh} disabled={overview.isFetching || equal.isFetching} aria-label="刷新行情">
            <RefreshCw aria-hidden="true" /><span className="hidden sm:inline">刷新</span>
          </Button>
        </div>
      </header>
      {overview.isError ? <Alert variant="destructive">
        <AlertDescription>{overview.data ? "行情刷新失败，显示上次成功读取的数据。" : "暂时无法读取指数行情，可刷新重试。"}</AlertDescription>
      </Alert> : null}
      {sourceMissing ? <Alert>
        <AlertDescription className="flex flex-wrap items-center gap-2">
          TuShare 数据源尚未启用或凭据无法读取。
          <Button asChild variant="link" size="sm" className="h-auto p-0"><Link href="/data/sources">查看数据源</Link></Button>
        </AlertDescription>
      </Alert> : null}
      <MarketDailyDashboard environment={environment.data} breadth={breadth.data} pending={environment.isPending}
        activity={activity.isError ? undefined : activity.data}
        sentiment={sentiment.isError ? undefined : sentiment.data} risk={risk.isError ? undefined : risk.data}
        error={environment.isError} retry={() => void environment.refetch()} onViewTrend={setDirectionView} />
      <MarketEnvironmentState data={environment.data} pending={environment.isPending} error={environment.isError}
        retry={() => void environment.refetch()} />
      <MarketOpportunityPanel data={environment.data?.state?.opportunities} tradeDate={environment.data?.trade_date}
        pending={environment.isPending || environment.data?.status === "loading"} error={environment.isError}
        retry={() => void environment.refetch()} />
      <section aria-labelledby="market-benchmark-title" className="grid min-w-0 gap-3">
        <h2 id="market-benchmark-title" className="text-base font-semibold">大盘基准</h2>
        <div className="grid grid-cols-2 gap-3 xl:grid-cols-4" aria-busy={overview.isPending}>
          {overview.isPending ? Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-36" />) : null}
          {market.map((item) => {
            const ratio = marketChange(item.close, item.previous_close);
            const difference = item.close !== null && item.previous_close !== null ? item.close - item.previous_close : null;
            return (
              <Card key={item.symbol} className="overflow-hidden border-t-2 border-t-primary/35">
                <Button variant="ghost" className="h-full w-full flex-col items-stretch justify-start gap-2 rounded-none px-3 py-3 text-left hover:bg-accent/45 sm:px-4"
                  onClick={() => open(item)}>
                  <span className="flex min-w-0 items-center justify-between gap-1">
                    <span className="truncate text-sm font-semibold sm:text-base">{item.name}</span>
                    <ChevronRight aria-hidden="true" className="shrink-0 text-muted-foreground" />
                  </span>
                  <span className="text-xs font-normal text-muted-foreground">
                    {item.symbol} · {item.source}
                  </span>
                  <span className="flex items-end justify-between gap-1">
                    <strong className="whitespace-nowrap text-xl leading-7 tabular-nums sm:text-2xl">{formatMarketNumber(item.close)}</strong>
                    <SeriesTrend values={item.recent_closes} className={cn("hidden shrink-0 lg:block xl:!h-7 xl:!w-14 2xl:!w-20", marketTone(ratio))} />
                  </span>
                  <span className={cn("flex flex-wrap gap-x-2 text-sm font-semibold tabular-nums", marketTone(ratio))}>
                    {ratio === null ? <span className="text-xs font-normal">{statusText(item)}</span> : (
                      <><span>{formatMarketPercent(ratio)}</span><span className="font-normal">{formatMarketNumber(difference, true)}</span></>
                    )}
                  </span>
                  {item.status === "delayed" ? (
                    <span className="text-xs font-normal text-muted-foreground">
                      {item.trade_date} · 延迟
                    </span>
                  ) : null}
                </Button>
              </Card>
            );
          })}
        </div>
      </section>
      <MarketDirectionPanel data={direction.data} pending={direction.isPending} error={direction.isError}
        view={directionView} onViewChange={setDirectionView} retry={() => void direction.refetch()}
        onOpen={(target, tab) => details?.open(target, tab)} />
      <MarketBreadthPanel data={breadth.data} pending={breadth.isPending} error={breadth.isError}
        retry={() => void breadth.refetch()} />
      <MarketActivityPanel data={activity.data} pending={activity.isPending} error={activity.isError}
        retry={() => void activity.refetch()} />
      <MarketSentimentPanel data={sentiment.data} pending={sentiment.isPending} error={sentiment.isError}
        retry={() => void sentiment.refetch()} />
      <MarketRiskPanel data={risk.data} pending={risk.isPending} error={risk.isError}
        retry={() => void risk.refetch()} />
      <section className="grid min-w-0 gap-3 lg:grid-cols-2" aria-label="指数分类">
        <BenchmarkTable title="规模与宽基" items={items.filter((item) => item.group === "size")} open={open} loading={overview.isPending} />
        <BenchmarkTable title="板块与风格" items={items.filter((item) => item.group === "style")} open={open} loading={overview.isPending} />
      </section>
      <Card>
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-2 px-4 py-3">
          <CardTitle asChild className="text-base"><h2>全市场等权指数</h2></CardTitle>
          <Button variant="ghost" size="sm" onClick={() => details?.open({
            kind: "equal-weight", symbol: "CN-A-EW", name: "全市场等权指数",
          })}>
            <ChartCandlestick aria-hidden="true" /> 查看走势
          </Button>
        </CardHeader>
        <CardContent className="grid items-center gap-4 px-4 pb-4 pt-0 md:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-2 tabular-nums">
            <strong className="text-2xl">{formatMarketNumber(equalToday?.close ?? null)}</strong>
            <span className={cn("font-semibold", marketTone(equalToday?.return_ratio ?? null))}>
              {formatMarketPercent(equalToday?.return_ratio ?? null)}
            </span>
            {equalToday ? <span className="text-sm text-muted-foreground">{equalToday.constituents.toLocaleString("zh-CN")} 只有效样本</span> : null}
            <span className="basis-full text-xs text-muted-foreground">
              {equalToday ? `${equalToday.trade_date} 收盘 · ` : ""}
              {equalPending ? "正在核验交易日行情" : equal.isError || equal.data?.status === "incomplete" ? "部分交易日尚未核齐" :
                equal.data?.status === "unconfigured" ? "待配置 TuShare" : "WealthQuant · TuShare"}
            </span>
          </div>
          <SeriesTrend wide values={equal.data?.rows.slice(-30).map((row) => row.close) ?? []} className="h-14 w-full text-primary md:h-16" />
        </CardContent>
      </Card>
      <PublicMarketPanel overseasOnly />
    </PageStack>
  );
}

function BenchmarkTable({ title, items, open, loading }: {
  title: string; items: MarketBenchmark[]; open: (item: MarketBenchmark) => void; loading: boolean;
}) {
  return (
    <Card>
      <CardHeader className="border-b border-border/70 px-4 py-3">
        <CardTitle asChild className="text-base"><h2>{title}</h2></CardTitle>
      </CardHeader>
      <CardContent className="p-0 sm:p-0">
        {loading ? <Skeleton className="m-4 h-44" /> : (
          <Table aria-label={title}>
            <TableHeader>
              <TableRow className="bg-muted/30">
                <TableHead className="px-4">指数</TableHead>
                <TableHead className="text-right">收盘</TableHead>
                <TableHead className="px-4 text-right">涨跌幅</TableHead>
                <TableHead className="hidden text-right sm:table-cell">近 14 日</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {items.map((item) => {
                const ratio = marketChange(item.close, item.previous_close);
                return <TableRow key={item.symbol} className="cursor-pointer" onClick={() => open(item)}>
                  <TableCell className="p-0">
                    <Button variant="ghost" size="sm" className="h-auto w-full items-start justify-start rounded-none px-3 py-2 text-left"
                      onClick={(event) => { event.stopPropagation(); open(item); }}>
                      <span className="grid gap-0.5">
                        <span className="font-semibold">{item.name}</span>
                        <span className="text-xs font-normal text-muted-foreground">{item.focus}</span>
                      </span>
                    </Button>
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{formatMarketNumber(item.close)}</TableCell>
                  <TableCell className={cn("px-4 text-right font-medium tabular-nums", marketTone(ratio))}>
                    {ratio === null ? <span className="text-xs font-normal">{statusText(item)}</span> : formatMarketPercent(ratio)}
                    {item.status === "delayed" ? <span className="block text-xs font-normal text-muted-foreground">{item.trade_date}</span> : null}
                  </TableCell>
                  <TableCell className="hidden py-0 pr-3 sm:table-cell">
                    <SeriesTrend values={item.recent_closes} className={cn("ml-auto w-14", marketTone(ratio))} />
                  </TableCell>
                </TableRow>;
              })}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}
