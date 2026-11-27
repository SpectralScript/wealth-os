"use client";

import { useQuery } from "@tanstack/react-query";
import { ChartCandlestick, FlaskConical, RefreshCw } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useState } from "react";

import { PageStack } from "@/components/layout/page-layout";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { Tabs, TabsContent } from "@/components/ui/tabs";
import { useSession } from "@/features/auth/session-context";
import { cn } from "@/lib/utils";

import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import { MarketDailyDashboard } from "./market-daily-dashboard";
import type { MarketDirectionView } from "./market-direction-panel";
import {
  formatMarketNumber, formatMarketPercent, marketTone,
  readMarketActivity, readMarketBreadth, readMarketDirection, readMarketEnvironment, readMarketEqualWeight, readMarketOverview,
  readMarketRisk, readMarketSentiment,
} from "./market-monitor-client";
import { MarketBenchmarkBoard, SeriesTrend } from "./market-benchmark-board";
import { MarketWorkspaceHeader, MarketWorkspaceTabs, useMarketWorkspaceView } from "./market-workspace-layout";

const panelLoading = () => <LoadingState>正在打开视图…</LoadingState>;
const MarketActivityPanel = dynamic(() => import("./market-activity-panel").then((module) => module.MarketActivityPanel), { loading: panelLoading });
const MarketBreadthPanel = dynamic(() => import("./market-breadth-panel").then((module) => module.MarketBreadthPanel), { loading: panelLoading });
const MarketDirectionPanel = dynamic(() => import("./market-direction-panel").then((module) => module.MarketDirectionPanel), { loading: panelLoading });
const MarketEnvironmentState = dynamic(() => import("./market-environment-state").then((module) => module.MarketEnvironmentState), { loading: panelLoading });
const MarketOpportunityPanel = dynamic(() => import("./market-opportunity-panel").then((module) => module.MarketOpportunityPanel), { loading: panelLoading });
const MarketRiskPanel = dynamic(() => import("./market-risk-panel").then((module) => module.MarketRiskPanel), { loading: panelLoading });
const MarketSentimentPanel = dynamic(() => import("./market-sentiment-panel").then((module) => module.MarketSentimentPanel), { loading: panelLoading });
const PublicMarketPanel = dynamic(() => import("./public-market-panel").then((module) => module.PublicMarketPanel), { loading: panelLoading });

const REFRESH = 300_000;

const views = [
  { value: "overview", label: "收盘与盘中" },
  { value: "trend", label: "趋势与广度" },
  { value: "activity", label: "活跃度与情绪" },
  { value: "risk", label: "市场风险" },
  { value: "strategy", label: "状态与策略" },
  { value: "benchmarks", label: "基准与全球" },
] as const;

const aliases = {
  "market-daily-title": "overview",
  "market-regime-title": "overview",
  "market-dimensions-title": "overview",
  "market-direction-title": "trend",
  "market-breadth-title": "trend",
  "market-activity-title": "activity",
  "market-sentiment-title": "activity",
  "market-risk-title": "risk",
  "market-state-title": "strategy",
  "market-opportunity-title": "strategy",
  "market-benchmark-title": "benchmarks",
} as const;

export function MarketEnvironment() {
  const { accessToken, user } = useSession();
  const details = useInstrumentMarketDialog();
  const view = useMarketWorkspaceView(views, aliases);
  const [directionView, setDirectionView] = useState<MarketDirectionView>("direction");
  const environment = useQuery({
    queryKey: ["market-monitor-environment", user?.id],
    queryFn: ({ signal }) => readMarketEnvironment(accessToken!, signal),
    enabled: Boolean(accessToken) && ["overview", "strategy"].includes(view.value), staleTime: 20_000, retry: false,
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
    enabled: Boolean(accessToken) && view.value === "benchmarks", staleTime: 20_000, retry: false,
    refetchInterval: (query) => query.state.data?.status === "loading" ? 2_000 : REFRESH,
  });
  const breadth = useQuery({
    queryKey: ["market-monitor-breadth", user?.id],
    queryFn: ({ signal }) => readMarketBreadth(accessToken!, signal),
    enabled: Boolean(accessToken) && ["overview", "trend"].includes(view.value), staleTime: 20_000, retry: false,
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
    enabled: Boolean(accessToken) && ["overview", "activity"].includes(view.value), staleTime: 20_000, retry: false,
    refetchInterval: (query) => query.state.data?.status === "loading" ||
      query.state.data?.industry_status === "loading" ? 4_000 : REFRESH,
  });
  const sentiment = useQuery({
    queryKey: ["market-monitor-sentiment", user?.id],
    queryFn: ({ signal }) => readMarketSentiment(accessToken!, signal),
    enabled: Boolean(accessToken) && ["overview", "activity"].includes(view.value), staleTime: 20_000, retry: false,
    refetchInterval: (query) => query.state.data?.status === "loading" ? 4_000 : REFRESH,
  });
  const risk = useQuery({
    queryKey: ["market-monitor-risk", user?.id],
    queryFn: ({ signal }) => readMarketRisk(accessToken!, signal),
    enabled: Boolean(accessToken) && ["overview", "risk"].includes(view.value), staleTime: 20_000, retry: false,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "loading" || status === "incomplete" ? 30_000 : REFRESH;
    },
  });
  const items = overview.data?.items ?? [];
  const equalToday = equal.data?.rows.at(-1);
  const equalPending = equal.isPending || equal.data?.status === "loading";
  const sourceMissing = items.length > 0 && items.every((item) => item.status === "unconfigured" || item.symbol === "881001.WI");
  const refreshQueries = view.value === "trend" ? [direction, breadth] :
    view.value === "activity" ? [activity, sentiment] :
      view.value === "risk" ? [risk] :
        view.value === "strategy" ? [environment] :
          view.value === "benchmarks" ? [overview, equal] : [environment, overview, breadth, activity, sentiment, risk];

  return (
    <PageStack className="gap-4">
      <MarketWorkspaceHeader title="市场环境"
        context={overview.data?.trade_date ? `A 股日线 · ${overview.data.trade_date} 收盘` : "A 股日线 · 盘后更新"}
        actions={<>
          <Button asChild variant="outline" size="sm"><Link href="/market/validation" prefetch={false}><FlaskConical />科学验证</Link></Button>
          <Button variant="outline" size="sm" onClick={() => refreshQueries.forEach((query) => void query.refetch())}
            disabled={!accessToken || refreshQueries.some((query) => query.isFetching)} aria-label="刷新当前视图">
            <RefreshCw aria-hidden="true" />刷新
          </Button>
        </>}
      />
      <Tabs value={view.value} onValueChange={view.setValue} activationMode="manual" className="min-w-0">
        <MarketWorkspaceTabs label="市场环境视图" views={views} />
        {sourceMissing && (view.value === "overview" || view.value === "benchmarks") ? <Alert className="mt-4">
          <AlertDescription className="flex flex-wrap items-center gap-2">
            TuShare 数据源尚未启用或凭据无法读取。
            <Button asChild variant="link" size="sm" className="h-auto p-0"><Link href="/data/sources">查看数据源</Link></Button>
          </AlertDescription>
        </Alert> : null}
        <TabsContent value="overview" className="mt-4 space-y-4">
          <MarketDailyDashboard environment={environment.data} breadth={breadth.data} pending={environment.isPending}
            activity={activity.isError ? undefined : activity.data}
            sentiment={sentiment.isError ? undefined : sentiment.data} risk={risk.isError ? undefined : risk.data}
            error={environment.isError} retry={() => void environment.refetch()} onViewTrend={setDirectionView} />
        </TabsContent>
        <TabsContent value="trend" className="mt-4 space-y-4">
          <MarketDirectionPanel data={direction.data} pending={direction.isPending} error={direction.isError}
            view={directionView} onViewChange={setDirectionView} retry={() => void direction.refetch()}
            onOpen={(target, tab) => details?.open(target, tab)} />
          <MarketBreadthPanel data={breadth.data} pending={breadth.isPending} error={breadth.isError} retry={() => void breadth.refetch()} />
        </TabsContent>
        <TabsContent value="activity" className="mt-4 space-y-4">
          <MarketActivityPanel data={activity.data} pending={activity.isPending} error={activity.isError} retry={() => void activity.refetch()} />
          <MarketSentimentPanel data={sentiment.data} pending={sentiment.isPending} error={sentiment.isError} retry={() => void sentiment.refetch()} />
        </TabsContent>
        <TabsContent value="risk" className="mt-4">
          <MarketRiskPanel data={risk.data} pending={risk.isPending} error={risk.isError} retry={() => void risk.refetch()} />
        </TabsContent>
        <TabsContent value="strategy" className="mt-4 space-y-4">
          <MarketEnvironmentState data={environment.data} pending={environment.isPending} error={environment.isError}
            retry={() => void environment.refetch()} />
          <MarketOpportunityPanel data={environment.data?.state?.opportunities} tradeDate={environment.data?.trade_date}
            pending={environment.isPending || environment.data?.status === "loading"} error={environment.isError}
            retry={() => void environment.refetch()} />
        </TabsContent>
        <TabsContent value="benchmarks" className="mt-4 space-y-4">
          <MarketBenchmarkBoard items={items} pending={overview.isPending} error={overview.isError}
            retry={() => void overview.refetch()} />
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
        </TabsContent>
      </Tabs>
    </PageStack>
  );
}
