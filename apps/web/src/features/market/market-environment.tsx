"use client";

import { useQuery } from "@tanstack/react-query";
import { Ellipsis, RefreshCw } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { marketWorkspaces } from "@/components/layout/main-navigation";
import { PageHeader } from "@/components/layout/page-header";
import { PageSectionLinks } from "@/components/layout/page-section-links";
import { PageStack } from "@/components/layout/page-layout";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Tabs, TabsContent } from "@/components/ui/tabs";
import { useSession } from "@/features/auth/session-context";
import { cn } from "@/lib/utils";

import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import { MarketDailyDashboard, MarketIntradayDashboard, MarketObservationAgenda, useMarketIntraday } from "./market-daily-dashboard";
import type { MarketDirectionView } from "./market-direction-panel";
import {
  formatMarketNumber, formatMarketPercent, marketChange, marketTone, type MarketBenchmark,
  readMarketActivity, readMarketBreadth, readMarketDirection, readMarketEnvironment, readMarketOverview,
  readMarketRisk, readMarketSentiment,
} from "./market-monitor-client";
import { MarketInstrumentSearchButton } from "./market-instrument-search";
import { MarketWorkspaceTabs, useMarketWorkspaceView } from "./market-workspace-layout";
import { PolicyCapitalContext } from "./policy-capital-context";

const panelLoading = () => <LoadingState>正在打开视图…</LoadingState>;
const MarketActivityPanel = dynamic(() => import("./market-activity-panel").then((module) => module.MarketActivityPanel), { loading: panelLoading });
const MarketBreadthPanel = dynamic(() => import("./market-breadth-panel").then((module) => module.MarketBreadthPanel), { loading: panelLoading });
const MarketDirectionPanel = dynamic(() => import("./market-direction-panel").then((module) => module.MarketDirectionPanel), { loading: panelLoading });
const MarketEnvironmentState = dynamic(() => import("./market-environment-state").then((module) => module.MarketEnvironmentState), { loading: panelLoading });
const MarketRegimeV5Panel = dynamic(() => import("./market-regime-v5").then((module) => module.MarketRegimeV5Panel), { loading: panelLoading });
const MarketOpportunityPanel = dynamic(() => import("./market-opportunity-panel").then((module) => module.MarketOpportunityPanel), { loading: panelLoading });
const MarketRiskPanel = dynamic(() => import("./market-risk-panel").then((module) => module.MarketRiskPanel), { loading: panelLoading });
const MarketSentimentPanel = dynamic(() => import("./market-sentiment-panel").then((module) => module.MarketSentimentPanel), { loading: panelLoading });
const PolicyCapitalMonitor = dynamic(() => import("./policy-capital-monitor").then((module) => module.PolicyCapitalMonitor), { loading: panelLoading });

const REFRESH = 300_000;

const views = [
  { value: "overview", label: "收盘总览" },
  { value: "intraday", label: "盘中观察" },
  { value: "trend", label: "趋势与广度" },
  { value: "activity", label: "成交与情绪" },
  { value: "risk", label: "市场风险" },
  { value: "policy-capital", label: "政策资金监测" },
  { value: "strategy", label: "状态与策略" },
] as const;

const aliases = {
  "market-daily-title": "overview",
  "market-regime-title": "overview",
  "market-dimensions-title": "overview",
  "market-supplement-title": "overview",
  "market-direction-title": "trend",
  "market-breadth-title": "trend",
  "market-activity-title": "activity",
  "market-sentiment-title": "activity",
  "market-risk-title": "risk",
  "market-state-title": "strategy",
  "v5-market-regime": "strategy",
  "market-global-regime": "strategy",
  "market-sector-regime": "strategy",
  "market-security-regime": "strategy",
  "market-opportunity-title": "strategy",
} as const;
const sectionLinks: Readonly<Record<string, readonly { label: string; anchor: keyof typeof aliases }[]>> = {
  trend: [{ label: "指数趋势", anchor: "market-direction-title" }, { label: "市场广度", anchor: "market-breadth-title" }],
  activity: [{ label: "成交活跃度", anchor: "market-activity-title" }, { label: "情绪与接力", anchor: "market-sentiment-title" }],
  strategy: [{ label: "全市场", anchor: "market-global-regime" },
    { label: "策略路由", anchor: "market-opportunity-title" },
    { label: "行业与题材", anchor: "market-sector-regime" }, { label: "证券", anchor: "market-security-regime" },
    { label: "辅助分类与风险", anchor: "market-state-title" }],
};

export function MarketEnvironment() {
  const { accessToken, user } = useSession();
  const details = useInstrumentMarketDialog();
  const view = useMarketWorkspaceView(views, aliases);
  const [directionView, setDirectionView] = useState<MarketDirectionView>("direction");
  const router = useRouter();
  const legacyBenchmarks = view.anchor === "benchmarks" || view.anchor === "market-benchmark-title";
  useEffect(() => {
    if (legacyBenchmarks) router.replace("/market/indices#quotes");
  }, [legacyBenchmarks, router]);
  const observingClose = view.value === "overview" && !legacyBenchmarks;
  const observingIntraday = view.value === "intraday";
  const intraday = useMarketIntraday(observingIntraday);
  const environment = useQuery({
    queryKey: ["market-monitor-environment", user?.id],
    queryFn: ({ signal }) => readMarketEnvironment(accessToken!, signal),
    enabled: Boolean(accessToken) && (observingClose || view.value === "strategy"), staleTime: 20_000, retry: false,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "loading" ? 3_000 : status === "incomplete" ? 25_000 : 30_000;
    },
  });
  const snapshotDay = environment.data?.trade_date;
  const observingConfirmed = Boolean(observingClose && snapshotDay && environment.data?.state);
  const overview = useQuery({
    queryKey: ["market-monitor-overview", user?.id],
    queryFn: ({ signal }) => readMarketOverview(accessToken!, signal),
    enabled: Boolean(accessToken) && observingClose, staleTime: 60_000, refetchInterval: REFRESH, retry: false,
  });
  const breadth = useQuery({
    queryKey: ["market-monitor-breadth", user?.id],
    queryFn: ({ signal }) => readMarketBreadth(accessToken!, signal),
    enabled: Boolean(accessToken) && (observingConfirmed || view.value === "trend"), staleTime: 20_000, retry: false,
    refetchInterval: (query) => query.state.data?.status === "loading" ? 3_000 : REFRESH,
  });
  const direction = useQuery({
    queryKey: ["market-monitor-direction", user?.id],
    queryFn: ({ signal }) => readMarketDirection(accessToken!, signal),
    enabled: Boolean(accessToken) && view.value === "trend", staleTime: 20_000, retry: false,
    refetchInterval: (query) => query.state.data?.status === "loading" ? 3_000 :
      breadth.data?.status === "loading" ? 10_000 : REFRESH,
  });
  const activity = useQuery({
    queryKey: ["market-monitor-activity", user?.id],
    queryFn: ({ signal }) => readMarketActivity(accessToken!, signal),
    enabled: Boolean(accessToken) && (observingConfirmed || view.value === "activity"), staleTime: 20_000, retry: false,
    refetchInterval: (query) => query.state.data?.status === "loading" ||
      query.state.data?.industry_status === "loading" ? 4_000 : REFRESH,
  });
  const sentiment = useQuery({
    queryKey: ["market-monitor-sentiment", user?.id],
    queryFn: ({ signal }) => readMarketSentiment(accessToken!, signal),
    enabled: Boolean(accessToken) && (observingConfirmed || view.value === "activity"), staleTime: 20_000, retry: false,
    refetchInterval: (query) => query.state.data?.status === "loading" ? 4_000 : REFRESH,
  });
  const risk = useQuery({
    queryKey: ["market-monitor-risk", user?.id],
    queryFn: ({ signal }) => readMarketRisk(accessToken!, signal),
    enabled: Boolean(accessToken) && (observingConfirmed || view.value === "risk"), staleTime: 20_000, retry: false,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "loading" || status === "incomplete" ? 30_000 : REFRESH;
    },
  });
  const items = overview.data?.items ?? [];
  const benchmarks = ["000001.SH", "000300.SH", "000905.SH", "000852.SH"].flatMap((symbol) => {
    const item = items.find((candidate) => candidate.symbol === symbol && candidate.close !== null);
    return item ? [item] : [];
  });
  const refreshQueries = view.value === "trend" ? [direction, breadth] :
    view.value === "activity" ? [activity, sentiment] :
      view.value === "risk" ? [risk] :
        view.value === "strategy" ? [environment] :
          observingIntraday ? [intraday] : observingClose ? [environment, overview, ...(observingConfirmed ? [breadth, activity, sentiment, risk] : [])] : [];

  return (
    <PageStack>
      <PageHeader title={marketWorkspaces.overview.label}
        description={observingIntraday ? "A 股盘中定点观测 · 北京时间" :
          observingClose && snapshotDay ? `A 股市场 · ${snapshotDay} 收盘快照` : undefined}
        actions={<>
          {accessToken ? <MarketInstrumentSearchButton compact /> : null}
          {accessToken ? <div className="hidden flex-wrap gap-2 sm:flex">
            <Button asChild variant="outline" size="sm"><Link href="/research/daily">日常研究</Link></Button>
            {view.value === "strategy" ? <Button asChild variant="outline" size="sm">
              <Link href="/quant/routing">策略路由</Link>
            </Button> : null}
          </div> : null}
          {accessToken ? <Popover>
            <PopoverTrigger asChild>
              <Button type="button" variant="outline" size="sm" className="sm:hidden"><Ellipsis aria-hidden="true" />更多入口</Button>
            </PopoverTrigger>
            <PopoverContent align="end" className="flex w-44 flex-col gap-1 p-1.5 sm:hidden">
              <Button asChild variant="ghost" size="sm" className="justify-start"><Link href="/research/daily">日常研究</Link></Button>
              {view.value === "strategy" ? <Button asChild variant="ghost" size="sm" className="justify-start">
                <Link href="/quant/routing">策略路由</Link>
              </Button> : null}
            </PopoverContent>
          </Popover> : null}
          {refreshQueries.length ? <Button variant="outline" size="sm" className="max-sm:size-9 max-sm:p-0"
            onClick={() => refreshQueries.forEach((query) => void query.refetch())}
            disabled={!accessToken || refreshQueries.some((query) => query.isFetching)} aria-label="刷新当前视图">
            <RefreshCw aria-hidden="true" /><span className="max-sm:sr-only">刷新</span>
          </Button> : null}
        </>}
      />
      <Tabs value={view.value} onValueChange={view.setValue} activationMode="manual"
        className="min-w-0 xl:[&_.scroll-mt-24]:scroll-mt-28">
        <MarketWorkspaceTabs label={`${marketWorkspaces.overview.label}视图`} views={views} pageNavigation />
        {sectionLinks[view.value] ? (
          <PageSectionLinks label="当前视图章节"
            items={sectionLinks[view.value].map(({ label, anchor }) => ({ label, href: `#${anchor}` }))} />
        ) : null}
        <TabsContent value="overview" className="mt-4 min-w-0 gap-4 data-[state=active]:grid">
          {legacyBenchmarks ? <Button asChild variant="outline" size="sm" className="justify-self-start">
            <Link href="/market/indices#quotes">查看 A 股指数</Link>
          </Button> : <MarketDailyDashboard environment={environment.data} breadth={breadth.data} pending={environment.isPending}
            activity={activity.isError ? undefined : activity.data}
            sentiment={sentiment.isError ? undefined : sentiment.data} risk={risk.isError ? undefined : risk.data}
            error={environment.isError} retry={() => void environment.refetch()} onViewTrend={setDirectionView}
            benchmarks={observingClose && benchmarks.length ? <MarketBenchmarkStrip items={benchmarks} summaryDate={snapshotDay}
              refreshFailed={overview.isError}
              open={(item) => details?.open({ kind: "index", name: item.name, symbol: item.symbol })} /> : undefined} />}
          {!legacyBenchmarks ? <MarketObservationAgenda /> : null}
        </TabsContent>
        <TabsContent value="intraday" className="mt-4 grid min-w-0 gap-3">
          <MarketIntradayDashboard query={intraday} />
          <MarketObservationAgenda />
        </TabsContent>
        <TabsContent value="trend" className="mt-4 min-w-0 gap-4 data-[state=active]:grid">
          <MarketDirectionPanel data={direction.data} pending={direction.isPending} error={direction.isError}
            view={directionView} onViewChange={setDirectionView} retry={() => void direction.refetch()}
            onOpen={(target, tab) => details?.open(target, tab)} />
          <MarketBreadthPanel data={breadth.data} pending={breadth.isPending} error={breadth.isError} retry={() => void breadth.refetch()} />
        </TabsContent>
        <TabsContent value="activity" className="mt-4 min-w-0 gap-4 data-[state=active]:grid">
          <MarketActivityPanel data={activity.data} pending={activity.isPending} error={activity.isError} retry={() => void activity.refetch()} />
          <MarketSentimentPanel data={sentiment.data} pending={sentiment.isPending} error={sentiment.isError} retry={() => void sentiment.refetch()} />
        </TabsContent>
        <TabsContent value="risk" className="mt-4">
          <MarketRiskPanel data={risk.data} pending={risk.isPending} error={risk.isError} retry={() => void risk.refetch()} />
        </TabsContent>
        <TabsContent value="policy-capital" className="mt-4 min-w-0"><PolicyCapitalMonitor /></TabsContent>
        <TabsContent value="strategy" className="mt-4 min-w-0 gap-4 data-[state=active]:grid">
          {environment.data?.regime_v5 ? <MarketRegimeV5Panel data={environment.data.regime_v5}
            tradeDate={environment.data.trade_date} status={environment.data.status} token={accessToken} owner={user?.id}
            riskTriggers={environment.data.state?.risk_triggers} strategyRoute={<MarketOpportunityPanel />} /> : <MarketOpportunityPanel />}
          {accessToken && user ? <PolicyCapitalContext token={accessToken} owner={user.id} /> : null}
          <MarketEnvironmentState data={environment.data} pending={environment.isPending} error={environment.isError}
            retry={() => void environment.refetch()} />
        </TabsContent>
      </Tabs>
    </PageStack>
  );
}

function MarketBenchmarkStrip({ items, summaryDate, refreshFailed, open }: {
  items: MarketBenchmark[];
  summaryDate?: string | null;
  refreshFailed: boolean;
  open: (item: MarketBenchmark) => void;
}) {
  return <Card density="compact">
    <CardHeader layout="toolbar">
      <div className="flex flex-wrap items-baseline gap-2">
        <CardTitle asChild><h2>宽基收盘快照</h2></CardTitle>
        {refreshFailed ? <span role="status" className="text-xs text-muted-foreground">更新失败 · 显示上次报价</span> : null}
      </div>
      <Button asChild size="sm" variant="ghost"><Link href="/market/indices#quotes">全部指数</Link></Button>
    </CardHeader>
    <CardContent className="grid grid-cols-2 gap-1 p-2 sm:grid-cols-4">
      {items.map((item) => {
        const change = marketChange(item.close, item.previous_close);
        return <Button key={item.symbol} variant="ghost" onClick={() => open(item)}
          className="grid h-auto min-w-0 justify-items-start gap-1 whitespace-normal p-2 text-left tabular-nums">
          <span className="text-sm font-semibold">{item.name}</span>
          <span className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
            <span className="text-base">{formatMarketNumber(item.close)}</span>
            <span className={cn("text-xs", marketTone(change))}>{formatMarketPercent(change)}</span>
          </span>
          <span className="text-xs font-normal text-muted-foreground">
            {item.trade_date ?? "—"}{item.status === "delayed" ? " · 上次可用" :
              summaryDate && item.trade_date !== summaryDate ? " · 与总览日期不同" : ""}
          </span>
        </Button>;
      })}
    </CardContent>
  </Card>;
}
