"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Minus, Pencil } from "lucide-react";
import { useMemo, useRef, useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DataTable } from "@/components/ui/data-table";
import { DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { FactGrid } from "@/components/ui/fact-grid";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { TableCell, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent } from "@/components/ui/tabs";
import { useSession } from "@/features/auth/session-context";
import { DataPlatformErrorState } from "@/features/data-platform/data-platform-presenters";
import { trendMetricPoints } from "@/features/metrics/metric-history-data";
import type { HistoryDataset, HistoryMetric } from "@/features/metrics/metric-history";
import { technicalPriceMetrics } from "@/features/metrics/metric-series-catalog";
import { readWatchlistConstituents, readWatchlistMarket, watchlistStockSymbol } from "@/lib/api/watchlists";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import type { MarketDetailTab } from "./instrument-market-dialog";
import {
  InstrumentConstituentsPanel, MarketPriceFactorCards, MarketTechnicalCard, PriceMetricCards, TrendQualityCard,
  type ConstituentView, type MarketInstrumentTarget, type StockGroupTarget,
} from "./instrument-market-panels";
import { InstrumentQuoteSummary } from "./instrument-quote-summary";
import { createMarketViewports, MarketChartPeriodControl, type MarketBarPeriod } from "./market-chart-period";
import { MarketFavoriteButton, marketFavoriteKey } from "./market-favorite-action";
import { formatMarketNumber, formatMarketPercent, readCalculatedBoardIndex, type BoardIndexWeighting } from "./market-monitor-client";
import type { CalculatedBoardIndexTarget } from "./market-board-targets";
import { MarketPriceChart } from "./market-price-chart";
import { MarketStockGroupEditor } from "./market-stock-group-editor";
import { cacheStockGroup, useStockGroups } from "./market-stock-group-state";
import { marketTrendQuery, type MarketTrendSettings } from "./market-trend-settings";
import { MarketWorkspaceTabs } from "./market-workspace-layout";
import { useMarketChartHistory } from "./use-market-chart-history";
import type { MarketChartViewportRef } from "./wealth-market-chart-data";

type GroupMarket = OpenApiSchemas["StockGroupMarketRead"];
const historyLength = 120;
const technical = technicalPriceMetrics("index");
const groupMetrics: HistoryMetric[] = [
  { key: "close", label: "收盘点位", unit: "index" },
  { key: "change", label: "涨跌幅", unit: "percent" },
  { key: "rsi", label: "相对强弱指标 RSI", unit: "number" },
  { key: "momentum5", label: "5 期动量", unit: "percent" },
  { key: "momentum20", label: "20 期动量", unit: "percent" },
  { key: "momentum60", label: "60 期动量", unit: "percent" },
  { key: "volatility", label: "20 期波动率", unit: "percent" },
  { key: "maximumDrawdown", label: "60 期最大回撤", unit: "percent" },
  ...technical.macd, ...technical.relative,
];

function useStockGroupHistory(token: string | null | undefined, account: string, target: StockGroupTarget | CalculatedBoardIndexTarget,
  period: MarketBarPeriod, trend: MarketTrendSettings, weighting: BoardIndexWeighting, active: boolean, prefetch: boolean) {
  const trendParams = marketTrendQuery(trend);
  return useMarketChartHistory({
    queryKey: ["market-stock-group-index", account, target.symbol, period, trendParams, weighting],
    enabled: active && Boolean(token), prefetch,
    async fetchPage(before, signal, anchor) {
      const page = target.kind === "board-index"
        ? await readCalculatedBoardIndex(token!, target.board.symbol, historyLength, signal, trendParams, period, weighting, before, anchor)
        : await readWatchlistMarket(token!, target.symbol, historyLength, signal, trendParams, period, period === "day", { before, asOf: anchor, weighting });
      if (before && (page.status === "unavailable" || page.status === "unconfigured")) throw new Error("历史行情暂不可用。");
      return { ...page, rows: page.rows ?? [], adjustment_anchor: page.trade_date };
    },
  });
}

function priceDataset(id: string, name: string, data: GroupMarket | undefined, period: MarketBarPeriod): HistoryDataset {
  const rows = data?.rows ?? [];
  const native = new Map(data?.price_history?.map((point) => [point.date, point.values]));
  const points = trendMetricPoints(rows).map((point, i) => ({ ...point, values: {
    ...native.get(point.date), ...point.values,
    close: rows[i].close, change: rows[i].return_ratio,
    previousClose: previousClose(rows[i]),
  } }));
  return { id: `stock-group:${id}:${period}${data?.weighting === "price" ? ":price" : ""}`, name, description: "按成分快照回溯的指数观测。",
    frequency: period === "day" ? "日线" : undefined, metrics: period === "day" ? groupMetrics : groupMetrics.slice(0, 2), points };
}

function previousClose(row: OpenApiSchemas["StockGroupPointRead"]) {
  return row.return_ratio == null ? null : row.close / (1 + row.return_ratio);
}

export function StockGroupMarketContent({ target, period, trend, tab, viewports, constituents, tabs, switcher,
  minimize, setPeriod, setTrend, setTab, setConstituents, weighting, setWeighting, onOpen }: {
  target: StockGroupTarget | CalculatedBoardIndexTarget; period: MarketBarPeriod; trend: MarketTrendSettings; tab: MarketDetailTab;
  constituents: ConstituentView; tabs: { value: string; label: string }[];
  viewports: Record<MarketBarPeriod, MarketChartViewportRef>;
  switcher?: ReactNode; minimize: () => void;
  setPeriod: (period: MarketBarPeriod) => void; setTrend: (trend: MarketTrendSettings) => void;
  weighting: BoardIndexWeighting; setWeighting: (weighting: BoardIndexWeighting) => void;
  setTab: (tab: MarketDetailTab) => void; setConstituents: (view: ConstituentView) => void;
  onOpen: (target: MarketInstrumentTarget) => void;
}) {
  const { accessToken, user } = useSession();
  const client = useQueryClient();
  const account = user?.id ?? "anonymous";
  const [editing, setEditing] = useState(false);
  const [priceViewports] = useState(() => createMarketViewports());
  const editButton = useRef<HTMLButtonElement>(null);
  const calculated = target.kind === "board-index";
  const groups = useStockGroups(!calculated);
  const group = groups.data?.find((item) => item.id === target.symbol);
  const symbols = group?.items.map(watchlistStockSymbol).filter(Boolean).sort() ?? [];
  const daily = useStockGroupHistory(accessToken, account, target, "day", trend, weighting, tab !== "constituents", period === "day" && tab === "chart");
  const projectionPeriod = period === "day" ? "week" : period;
  const projected = useStockGroupHistory(accessToken, account, target, projectionPeriod, trend, weighting,
    period !== "day" && tab === "chart", period !== "day" && tab === "chart");
  const members = useQuery({
    queryKey: ["market-stock-group-constituents", account, target.symbol],
    queryFn: ({ signal }) => readWatchlistConstituents(accessToken!, target.symbol, signal),
    enabled: Boolean(accessToken && editing), staleTime: 60_000, retry: false,
  });
  const market = period === "day" ? daily : projected;
  const title = group?.name ?? target.name;
  const dailyHead = daily.head;
  const dailyPages = daily.data?.pages;
  const dataset = useMemo(() => priceDataset(target.symbol, title, dailyHead && {
    ...dailyHead, rows: daily.rows, price_history: dailyPages?.flatMap((page) => page.price_history ?? []),
  }, "day"), [target.symbol, title, dailyHead, daily.rows, dailyPages]);
  const data = market.head;
  const chartRows = market.rows;
  const chartDataset = useMemo(() => period === "day" ? dataset : priceDataset(target.symbol, title, data && { ...data, rows: chartRows }, period),
    [dataset, data, chartRows, period, target.symbol, title]);
  const latest = dailyHead?.rows.at(-1);
  const metrics = dataset.points.at(-1)?.values;
  const names = new Map(members.data?.constituents?.flatMap((member) => member.name ? [[member.symbol, member.name] as const] : []));
  const issue = data?.status === "unavailable";
  const quote = latest ? { ...latest, previous_close: previousClose(latest) } : undefined;
  const weightLabel = weighting === "equal" ? "按当日有效成分等权" : "按当日除权参考昨收加权";
  const edit = <Button ref={editButton} variant="outline" size="sm" disabled={!group} onClick={() => setEditing(true)}>
    <Pencil aria-hidden="true" />编辑成分
  </Button>;
  return <>
    <div className="shrink-0 border-b border-border bg-muted/30 px-3 py-2 sm:px-4">
      <DialogHeader className={cn("mb-1 flex-row flex-wrap items-center gap-x-3 gap-y-0.5 pr-20", switcher && "sm:pr-52")}>
        <DialogTitle data-market-window-heading tabIndex={-1} className="text-lg leading-tight sm:text-xl">{title}</DialogTitle>
        <DialogDescription className="text-xs">
          {calculated ? "行业板块 · 自编指数" : "自定义板块 · 自编指数"}
        </DialogDescription>
        {calculated ? <MarketFavoriteButton target={{ kind: target.board.boardKind, symbol: target.board.symbol, name: title }} />
          : group && !group.is_default ? <MarketFavoriteButton target={{ kind: "stock-group", symbol: target.symbol, name: title }} /> : null}
        {!calculated ? edit : null}
        {tab !== "constituents" ? <Select value={weighting} onValueChange={(value: BoardIndexWeighting) => setWeighting(value)}>
          <SelectTrigger className="h-8 w-auto" aria-label="指数加权方式"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="equal">等权</SelectItem><SelectItem value="price">价格加权</SelectItem></SelectContent>
        </Select> : null}
      </DialogHeader>
      {switcher ? <div className="mt-2 sm:absolute sm:right-24 sm:top-3 sm:mt-0">{switcher}</div> : null}
      <Button variant="ghost" size="icon" className="absolute right-12 top-2 size-8 sm:top-3" onClick={minimize}
        aria-label="缩小到行情停靠栏" title="缩小到行情停靠栏"><Minus aria-hidden="true" /></Button>
      {tab !== "constituents" ? <InstrumentQuoteSummary target={calculated ? { ...target, kind: "equal-weight" } : target} quote={quote} subject={dataset}
        quoteStatus={latest && dailyHead?.trade_date && latest.trade_date !== dailyHead.trade_date ? "上次可用行情" : null}
        pending={daily.isPending} failed={daily.isError} onRetry={() => void daily.refetch()} /> : null}
    </div>
    <Tabs value={tab} onValueChange={(value) => setTab(value as MarketDetailTab)} activationMode="manual"
      className="flex min-h-0 flex-1 flex-col">
      <div className="shrink-0 px-3 sm:px-4"><MarketWorkspaceTabs label="标的详情" views={tabs} level={1} /></div>
      <div key={tab} className={cn("min-h-0 min-w-0 flex-1 overflow-y-auto overscroll-contain px-3 sm:px-4",
        tab === "chart" ? "flex flex-col py-2" : "py-4")}>
        <TabsContent value="chart" className="mt-0 min-w-0 flex-1 flex-col gap-2 data-[state=active]:flex">
          {!chartRows.length ? <MarketChartPeriodControl value={period} onChange={setPeriod} closeOnly compact /> : null}
          {market.isPending ? <LoadingState>正在计算板块指数…</LoadingState> : null}
          {market.isError && !market.controls.failed ? <DataPlatformErrorState error={market.error} onRetry={() => void market.refetch()} /> : null}
          {chartRows.length ? <>
            {data?.membership_date ? <p className="text-xs text-muted-foreground">
              成分快照 {data.membership_date} · {data.valid_members ?? 0} / {data.member_count ?? 0} 只有效 · {weightLabel}
              {data.status === "incomplete" ? " · 展示最近连续可用区间" : null}
            </p> : data?.status === "incomplete" ? <p role="status" className="text-xs text-muted-foreground">部分成分行情缺失，走势按有效样本计算。</p> : null}
            <MarketPriceChart key={`${period}:${weighting}`} rows={chartRows} mode="close" period={period}
              viewport={(weighting === "equal" ? viewports : priceViewports)[period]} history={market.controls}
              fitViewport chartControls={<MarketChartPeriodControl value={period} onChange={setPeriod} closeOnly compact />}
              trendSettings={trend} onTrendChange={setTrend} source={{ mode: "stock-group", subject: chartDataset }} />
            <details className="min-w-0 shrink-0 border-t pt-1.5 text-xs">
              <summary className="cursor-pointer font-medium">{period === "day" ? "交易日明细" : "周期明细"}</summary>
              <DataTable aria-label="自编指数明细" rows={chartRows} pageSize={15}
                containerClassName="mt-2 max-h-[min(45dvh,26rem)]" headerClassName="sticky top-0 z-10 bg-muted"
                initialSort={{ column: 0, direction: "descending" }} columns={[
                  { label: "日期", value: row => row.trade_date },
                  { label: "收盘点位", value: row => row.close, className: "text-right" },
                  { label: "涨跌幅", value: row => row.return_ratio, className: "text-right" },
                  { label: period === "day" ? "有效样本" : "期末有效样本", value: row => row.constituents, className: "text-right" },
                ]}>{shown => shown.map((row) => <TableRow key={row.trade_date}>
                  <TableCell>{row.trade_date}</TableCell><TableCell className="text-right">{formatMarketNumber(row.close)}</TableCell>
                  <TableCell className="text-right">{formatMarketPercent(row.return_ratio)}</TableCell>
                  <TableCell className="text-right">{row.constituents ?? "—"}</TableCell>
                </TableRow>)}</DataTable>
            </details>
          </> : !market.isPending && !market.isError ? <EmptyState
            title={data?.status === "unconfigured" ? "TuShare 数据源尚未启用" : issue ? "行情暂不可用" : "所选周期暂无行情"}
            action={issue ? <Button variant="outline" size="sm" onClick={() => void market.refetch()}>重试</Button> : undefined}
            actionItems={data?.status === "unconfigured" ? [{ href: "/data/sources", label: "查看数据源" }] : undefined} /> : null}
        </TabsContent>
        <TabsContent value="constituents" className="mt-0">
          <InstrumentConstituentsPanel target={calculated ? target.board : target} view={constituents} onChange={setConstituents} onOpen={onOpen} />
        </TabsContent>
        <TabsContent value="profile" className="mt-0">
          <Card variant="flat"><CardHeader><CardTitle asChild className="text-base"><h3>基本资料</h3></CardTitle></CardHeader>
            <CardContent className="grid gap-3">
              <FactGrid facts={[
                { label: "板块", value: title },
                { label: "成分股", value: calculated && dailyHead?.member_count == null ? "—" : `${dailyHead?.member_count ?? symbols.length} 只 A 股` },
                { label: "当日有效样本", value: dailyHead?.trade_date ? `${dailyHead.valid_members ?? 0} 只` : "—" },
                { label: "加权方式", value: weightLabel },
                { label: "行情数据", value: "TuShare 日线" },
                ...(dailyHead?.base_date ? [{ label: "基日", value: dailyHead.base_date }] : []),
                ...(dailyHead?.membership_date ? [{ label: "成分快照日", value: dailyHead.membership_date }] : []),
                { label: "基点", value: formatMarketNumber(dailyHead?.base_level ?? null) },
              ]} />
              <p className="text-xs text-muted-foreground">按同一成分快照回溯历史，可能存在成分选择偏差。收盘点位由当日有效成分的除权收益链式计算。</p>
              {group?.description ? <p className="text-sm">{group.description}</p> : null}
            </CardContent>
          </Card>
        </TabsContent>
        <TabsContent value="metrics" className="mt-0 grid gap-3 lg:grid-cols-2">
          <div className="grid min-w-0 gap-3">
            <MarketTechnicalCard quote={latest} analytics={dailyHead?.analytics} loading={daily.isPending} history={dataset} priceHistory={dataset} />
            <TrendQualityCard quote={latest} loading={daily.isPending} history={dataset} />
          </div>
          <PriceMetricCards day={latest?.trade_date} kind="index" subject={dataset} values={metrics}
            pending={daily.isPending} failed={daily.isError} onRetry={() => void daily.refetch()} />
        </TabsContent>
        <TabsContent value="factors" className="mt-0">
          <MarketPriceFactorCards quote={latest} analytics={dailyHead?.analytics} loading={daily.isPending} history={dataset} />
        </TabsContent>
      </div>
    </Tabs>
    {editing && group && accessToken ? <MarketStockGroupEditor group={group} token={accessToken} names={names}
      onClose={() => setEditing(false)} onCloseAutoFocus={(event) => { event.preventDefault(); editButton.current?.focus(); }}
      onSaved={(saved) => {
        cacheStockGroup(client, account, saved);
        void client.invalidateQueries({ queryKey: marketFavoriteKey(account), exact: true });
        setEditing(false);
      }} /> : null}
  </>;
}
