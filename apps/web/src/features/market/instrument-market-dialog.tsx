"use client";

import type { HistorySubject, HistoryDataset } from "@/features/metrics/metric-history";
import { metricPoints } from "@/features/metrics/metric-history-data";

import { useQuery } from "@tanstack/react-query";
import { ChartCandlestick, ChevronUp, Layers, Maximize2, Minus, X } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { createContext, useContext, useRef, useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { DataTable } from "@/components/ui/data-table";
import { TableCell, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent } from "@/components/ui/tabs";
import { useSession } from "@/features/auth/session-context";
import { cn } from "@/lib/utils";

import {
  InstrumentConstituentsPanel, type ConstituentView,
  InstrumentFactorPanel, InstrumentMetricsPanel, InstrumentProfilePanel, type MarketQuote,
  marketAmount, useInstrumentMarketDetail, type MarketInstrumentTarget,
} from "./instrument-market-panels";
import {
  formatInstrumentPrice, formatMarketNumber, formatMarketPercent, marketChange,
  readMarketEqualWeight, readMarketHistoryPage, type MarketKind, type MarketPriceAdjustment,
} from "./market-monitor-client";
import { defaultMarketTrend, marketTrendQuery, type MarketTrendSettings } from "./market-trend-settings";
import { MarketWorkspaceTabs } from "./market-workspace-layout";
import { MarketPriceChart } from "./market-price-chart";
import { MarketStockGroupActions } from "./market-add-to-stock-group";
import { useMarketChartHistory } from "./use-market-chart-history";
import { createMarketViewports, MarketChartPeriodControl, marketBarLabels, type MarketBarPeriod } from "./market-chart-period";
import { defaultMarketAdjustment, MarketAdjustmentNotice, MarketChartAdjustmentControl } from "./market-chart-adjustment";
import type { MarketChartViewportRef, WealthMarketPriceView } from "./wealth-market-chart-data";
import { InstrumentQuoteSummary } from "./instrument-quote-summary";
import { stockListingLabel } from "./stock-listing";

const MarketChart = dynamic(
  () => import("./wealth-market-chart").then((module) => module.WealthMarketChart),
  { ssr: false, loading: () => <LoadingState>正在打开图表…</LoadingState> },
);

const detailTabs = { chart: "行情", constituents: "成分", profile: "资料", metrics: "指标", factors: "因子" } as const;
export type MarketDetailTab = keyof typeof detailTabs;
type MarketWindow = MarketInstrumentTarget & {
  viewports: Record<MarketBarPeriod, MarketChartViewportRef>; period: MarketBarPeriod;
  view: WealthMarketPriceView; trend: MarketTrendSettings; tab: MarketDetailTab;
  constituents: ConstituentView;
  adjustment?: MarketPriceAdjustment;
};
type MarketWindowPreferences = Pick<MarketWindow, "viewports" | "period" | "view" | "trend" | "tab" | "constituents" | "adjustment">;
const detailViews = Object.entries(detailTabs).map(([value, label]) => ({ value, label }));
const singleInstrumentViews = detailViews.filter(({ value }) => value !== "constituents");
const initialWindow = (target: MarketInstrumentTarget & Partial<MarketWindow>): MarketWindow =>
  ({ viewports: createMarketViewports(), period: "day", view: "price", trend: defaultMarketTrend, tab: "chart", constituents: { keyword: "", page: 0 }, ...target });
const keyOf = ({ kind, symbol }: MarketInstrumentTarget) => `${kind}:${symbol}`;
const MarketWindowsContext = createContext<{
  windows: MarketWindow[];
  open: (target: MarketInstrumentTarget & Partial<MarketWindow>, tab?: MarketDetailTab) => void;
  remove: (target: MarketInstrumentTarget) => void;
} | null>(null);

export const useInstrumentMarketDialog = () => useContext(MarketWindowsContext);

export function InstrumentMarketProvider({ children }: { children: ReactNode }) {
  const [current, setCurrent] = useState<MarketWindow>();
  const [windows, setWindows] = useState<MarketWindow[]>([]);
  const [focusTarget, setFocusTarget] = useState<string>();
  const opener = useRef<HTMLElement | null>(null);

  function open(target: MarketInstrumentTarget & Partial<MarketWindow>, tab?: MarketDetailTab) {
    if (!current) opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const existing = windows.find((item) => keyOf(item) === keyOf(target));
    const previous = current && keyOf(current) !== keyOf(target) ? current : undefined;
    const next = existing ? { ...existing, listing_board: target.listing_board ?? existing.listing_board } : initialWindow(target);
    setCurrent(tab ? { ...next, tab } : next);
    setWindows((items) => (previous ? [...items, previous] : items).filter((item) => keyOf(item) !== keyOf(target)));
    setFocusTarget(previous ? keyOf(previous) : undefined);
  }

  function remove(target: MarketInstrumentTarget) {
    setWindows((items) => items.filter((item) => keyOf(item) !== keyOf(target)));
  }

  function minimize() {
    if (!current) return;
    setWindows((items) => [...items, current]);
    setFocusTarget(keyOf(current));
    setCurrent(undefined);
  }

  return (
    <MarketWindowsContext.Provider value={{ windows, open, remove }}>
      {children}
      <Dialog open={Boolean(current)} onOpenChange={(isOpen) => !isOpen && setCurrent(undefined)}>
        <DialogContent layout="custom" size="workspace" className="flex h-[min(94dvh,62rem)] w-[calc(100%-1rem)] min-w-0 flex-col gap-0 overflow-hidden p-0"
          onCloseAutoFocus={(event) => {
            event.preventDefault();
            const dockButton = focusTarget ? document.getElementById(`market-dock-${focusTarget}`) : null;
            (dockButton ?? (opener.current?.isConnected ? opener.current : document.getElementById("main-content")))?.focus();
          }}>
          {current ? (
            <InstrumentMarketContent key={keyOf(current)} target={current} minimize={minimize} onNavigate={() => setCurrent(undefined)}
              switcher={windows.length ? <MarketWindowSwitcher windows={windows} onSelect={open} /> : null}
              setView={(view) => setCurrent({ ...current, view })}
              setPeriod={(period) => setCurrent({ ...current, period })}
              setAdjustment={(adjustment) => setCurrent({ ...current, adjustment })}
              setTrend={(trend) => setCurrent({ ...current, trend })}
              setTab={(tab) => setCurrent({ ...current, tab })}
              setConstituents={(constituents) => setCurrent({ ...current, constituents })}
              onOpen={open} />
          ) : null}
        </DialogContent>
      </Dialog>
    </MarketWindowsContext.Provider>
  );
}

function MarketWindowSwitcher({ windows, onSelect }: {
  windows: MarketWindow[]; onSelect: (target: MarketWindow) => void;
}) {
  return <Popover>
    <PopoverTrigger asChild>
      <Button type="button" variant="outline" size="sm"><Layers aria-hidden="true" />停靠标的
        <span className="tabular-nums text-muted-foreground">{windows.length}</span>
      </Button>
    </PopoverTrigger>
    <PopoverContent aria-label="切换停靠标的" align="end" className="max-w-[calc(100vw-2rem)] p-1.5">
      <ul className="grid max-h-[45dvh] gap-1 overflow-auto">
        {windows.map((item) => <li key={keyOf(item)} className="min-w-0">
          <Button type="button" variant="ghost" onClick={() => {
            onSelect(item);
            requestAnimationFrame(() => document.querySelector<HTMLElement>("[data-market-window-heading]")?.focus({ preventScroll: true }));
          }} className="h-auto w-full min-w-0 justify-start whitespace-normal text-left">
            <span className="min-w-0 break-words">{item.name}</span>
            {item.symbol !== item.name && item.kind !== "equal-weight" ?
              <span className="shrink-0 text-xs tabular-nums text-muted-foreground">{item.symbol}</span> : null}
          </Button>
        </li>)}
      </ul>
    </PopoverContent>
  </Popover>;
}

export function MarketDock() {
  const context = useInstrumentMarketDialog();
  if (!context?.windows.length) return null;

  return (
    <aside aria-label="行情停靠栏" data-market-dock
      className="sticky bottom-2 z-[9] order-last w-full min-w-0 xl:bottom-auto xl:top-24 xl:w-48 xl:shrink-0">
      <Card className="max-xl:flex-row max-xl:shadow-md">
        <CardHeader className="shrink-0 flex-row items-center gap-2 px-3 py-2.5 max-xl:border-r">
          <ChartCandlestick aria-hidden="true" className="size-4 text-primary" />
          <CardTitle asChild className="text-sm max-xl:sr-only"><h2>行情停靠栏</h2></CardTitle>
        </CardHeader>
        <CardContent className="px-2 pb-2 pt-0 max-xl:p-1 sm:px-2 sm:pb-2">
          <ul className="flex max-h-[65dvh] min-w-0 gap-1 overflow-auto xl:flex-col">
            {context.windows.map((target, index) => (
              <li key={keyOf(target)} className="flex max-w-60 shrink-0 items-center gap-0.5 xl:border-t xl:border-border/70">
                <Button id={`market-dock-${keyOf(target)}`} variant="ghost" size="sm"
                  className="h-auto min-w-0 flex-1 justify-start px-2 py-1.5 text-left"
                  aria-label={`恢复 ${target.name}`} onClick={() => context.open(target)}>
                  <span className="grid min-w-0 gap-0.5">
                    <span className="truncate leading-5">{target.name}</span>
                    {target.kind !== "equal-weight" && target.name !== target.symbol ?
                      <span className="text-xs font-normal text-muted-foreground">{target.symbol}</span> : null}
                  </span>
                  <ChevronUp className="ml-auto hidden text-muted-foreground xl:block" aria-hidden="true" />
                </Button>
                <Button variant="ghost" size="icon" className="size-7 shrink-0"
                  aria-label={`移除 ${target.name}`} onClick={() => {
                    const adjacent = context.windows[index + 1] ?? context.windows[index - 1];
                    context.remove(target);
                    requestAnimationFrame(() => document.getElementById(adjacent ? `market-dock-${keyOf(adjacent)}` : "main-content")?.focus());
                  }}>
                  <X aria-hidden="true" />
                </Button>
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>
    </aside>
  );
}

export function InlineInstrumentMarket({ target, chartPeriod, onChartPeriodChange, showIdentity = true }: {
  target: MarketInstrumentTarget;
  showIdentity?: boolean;
  chartPeriod?: MarketBarPeriod;
  onChartPeriodChange?: (period: MarketBarPeriod) => void;
}) {
  const details = useInstrumentMarketDialog();
  const [preferences, setPreferences] = useState<MarketWindowPreferences>(() => initialWindow(target));
  const view = { ...preferences, ...target, period: chartPeriod ?? preferences.period };

  return <InstrumentMarketContent key={keyOf(target)} target={view} inline showIdentity={showIdentity}
    expand={details ? () => details.open({ ...view, viewports: createMarketViewports(view.viewports) }) : undefined}
    setView={(mode) => setPreferences((current) => ({ ...current, view: mode }))}
    setPeriod={onChartPeriodChange ?? ((period) => setPreferences((current) => ({ ...current, period })))}
    setAdjustment={(adjustment) => setPreferences((current) => ({ ...current, adjustment }))}
    setTrend={(trend) => setPreferences((current) => ({ ...current, trend }))}
    setTab={(tab) => setPreferences((current) => ({ ...current, tab }))}
    setConstituents={(constituents) => setPreferences((current) => ({ ...current, constituents }))}
    onOpen={details?.open ?? (() => {})} />;
}

function useInstrumentChartHistory(accessToken: string | null | undefined, userId: string | undefined,
  target: MarketWindow, period: MarketBarPeriod, adjustment: MarketPriceAdjustment, enabled: boolean, prefetch: boolean) {
  const trendQuery = marketTrendQuery(target.trend);
  return useMarketChartHistory({
    queryKey: ["market-monitor-history", userId, target.kind, target.symbol, trendQuery, period, adjustment],
    async fetchPage(before, signal, anchor) {
      const page = await readMarketHistoryPage(accessToken!, target.kind as MarketKind, target.symbol, before, signal, trendQuery, period, { adjustment, anchor });
      if (before && ["delayed", "unavailable", "unconfigured"].includes(page.status)) throw new Error("历史行情暂不可用。");
      return page;
    },
    enabled: Boolean(accessToken) && enabled,
    prefetch,
  });
}

function InstrumentMarketContent({ target, inline = false, showIdentity = true, expand, minimize, switcher, setView, setTrend, setPeriod, setAdjustment, onNavigate,
  setTab, setConstituents, onOpen }: {
  target: MarketWindow; inline?: boolean; showIdentity?: boolean; expand?: () => void; minimize?: () => void;
  onNavigate?: () => void;
  setView: (view: WealthMarketPriceView) => void;
  setPeriod: (period: MarketBarPeriod) => void;
  setAdjustment: (adjustment: MarketPriceAdjustment) => void;
  setTrend: (trend: MarketTrendSettings) => void;
  setTab: (tab: MarketDetailTab) => void;
  setConstituents: (view: ConstituentView) => void;
  onOpen: (target: MarketInstrumentTarget) => void;
  switcher?: ReactNode;
}) {
  const { accessToken, user } = useSession();
  const [showRows, setShowRows] = useState(false);
  const isEqual = target.kind === "equal-weight";
  const canAdjust = target.kind === "stock" || target.kind === "fund";
  const adjustment = canAdjust ? target.adjustment ?? defaultMarketAdjustment(target.kind) : "raw";
  const hasConstituents = isEqual || target.kind === "index";
  const trendQuery = marketTrendQuery(target.trend);
  const daySelected = target.period === "day";
  const chartPeriod = target.tab === "metrics" ? "day" : target.period;
  const usesRawDay = chartPeriod === "day" && adjustment === "raw";
  const showChart = target.tab === "chart";
  const history = useInstrumentChartHistory(accessToken, user?.id, target, "day", "raw", !isEqual, showChart && usesRawDay);
  const projection = useInstrumentChartHistory(accessToken, user?.id, target, chartPeriod, adjustment,
    !isEqual && !usesRawDay && (showChart || target.tab === "metrics"), !usesRawDay && showChart);
  const chart = usesRawDay ? history : projection;
  const equal = useQuery({
    queryKey: ["market-monitor-equal", user?.id, trendQuery],
    queryFn: ({ signal }) => readMarketEqualWeight(accessToken!, signal, trendQuery),
    enabled: Boolean(accessToken) && isEqual,
    staleTime: 20_000,
    placeholderData: (previous, query) => query?.queryKey[1] === user?.id ? previous : undefined,
    refetchInterval: (query) => query.state.data?.status === "loading" ? 2_000 : 300_000,
    retry: false,
  });
  const query = isEqual ? equal : history;
  const chartQuery = isEqual ? equal : chart;
  const snapshot = isEqual ? equal.data : history.head;
  const valuation = useInstrumentMarketDetail(target, "metrics",
    target.kind === "stock" || (target.kind === "index" && target.symbol !== "881001.WI"));
  const profile = useInstrumentMarketDetail(target, "profile", target.tab === "profile" || target.name === target.symbol ||
    (target.kind === "stock" && !target.listing_board));
  const name = profile.data?.fields?.find((field) => field.code === "name")?.value;
  const title = target.name === target.symbol && typeof name === "string" ? name : target.name;
  const quoteHref = target.kind === "stock" || target.kind === "fund"
    ? `/market/instruments?kind=${target.kind}&symbol=${encodeURIComponent(target.symbol)}#quotes` : undefined;
  const bars = history.rows;
  const points = equal.data?.rows ?? [];
  const latestBar = bars.at(-1);
  const last = isEqual ? points.at(-1) : latestBar;
  const source = isEqual ? "WealthQuant · TuShare" : history.head?.source ?? profile.data?.source;
  const issue = (query.isError && !history.controls.failed) || history.head?.status === "unavailable" || equal.data?.status === "incomplete";
  const unconfigured = snapshot?.status === "unconfigured";
  const chartIssue = (chartQuery.isError && !chart.controls.failed) || (!isEqual && chart.head?.status === "unavailable") || (isEqual && issue);
  const chartAvailable = (isEqual ? points : chart.rows).length > 0;
  const adjustmentStatus = chart.data?.pages.some((page) => page.adjustment_status === "partial")
    ? "partial" : chart.head?.adjustment_status;
  const quoteStatus = last && (snapshot?.status === "delayed" || (query.isError && !history.controls.failed)
    ? "上次可用行情" : isEqual && equal.data?.status === "incomplete" ? "快照待核验" : null);
  const detailLabel = daySelected ? "交易日明细" : `${marketBarLabels[target.period]}明细`;
  const subtitle = [
    target.kind === "equal-weight" ? "等权指数" : target.symbol,
    target.kind === "stock"
      ? stockListingLabel(target.symbol, profile.data?.listing_board ?? target.listing_board) || "A 股"
      : { index: "指数", fund: "场内基金", "equal-weight": null }[target.kind],
    source,
  ].filter(Boolean).join(" · ");
  const subject: HistorySubject | HistoryDataset = target.kind === "equal-weight" || target.symbol === "881001.WI"
    ? {
        name: title, description: "使用行情窗口已载入的交易日数据", frequency: "日线",
        points: metricPoints<MarketQuote>(target.kind === "equal-weight" ? points : bars, (row) => row.trade_date, (row) => ({
          close: row.close, change: marketChange(row.close, row.previous_close), previousClose: row.previous_close,
          open: "open" in row ? row.open : null, high: "high" in row ? row.high : null,
          low: "low" in row ? row.low : null, amount: "amount" in row ? row.amount : null,
        })),
      }
    : { scope: "price", symbol: target.symbol, name: title, kind: target.kind, asOf: last?.trade_date };
  const addToGroup = target.kind === "stock"
    ? <MarketStockGroupActions key={target.symbol} symbol={target.symbol} name={title} onNavigate={onNavigate} /> : null;

  return (
    <>
      <div className="shrink-0 border-b border-border bg-muted/30 px-4 pb-3 pt-4 sm:px-6">
        {inline ? showIdentity ? <div className="mb-3 flex items-start justify-between gap-2">
          <div className="min-w-0">
            <h2 className="break-words text-xl font-semibold leading-tight">{title}</h2>
            <p className="mt-1 text-sm text-muted-foreground">{subtitle}</p>
          </div>
          <div className="flex flex-wrap items-center justify-end gap-1.5">
            {addToGroup}
            {expand ? <Button variant="outline" size="sm" className="shrink-0 max-sm:size-8 max-sm:p-0"
              aria-label="弹出详情" onClick={expand}><Maximize2 aria-hidden="true" /><span className="hidden sm:inline">弹出详情</span></Button> : null}
          </div>
        </div> : null : <>
          <DialogHeader className={cn("mb-3 pr-20 text-left", switcher && "sm:pr-52")}>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <DialogTitle data-market-window-heading tabIndex={-1} className="text-xl">{title}</DialogTitle>
              {quoteHref ? <Button asChild variant="ghost" size="sm" className="h-7 px-2 text-xs">
                <Link href={quoteHref} prefetch={false} onNavigate={onNavigate}>在行情页查看</Link>
              </Button> : null}
              {addToGroup}
            </div>
            <DialogDescription>{subtitle}</DialogDescription>
          </DialogHeader>
          {switcher ? <div className="mt-2 sm:absolute sm:right-24 sm:top-3 sm:mt-0">{switcher}</div> : null}
          <Button variant="ghost" size="icon" className="absolute right-12 top-3 size-8"
            onClick={minimize} aria-label="缩小到行情停靠栏" title="缩小到行情停靠栏">
            <Minus aria-hidden="true" />
          </Button>
        </>}
        <InstrumentQuoteSummary target={{ ...target, name: title }} bar={latestBar} quote={last} subject={subject}
          quoteStatus={quoteStatus ?? null} valuation={valuation.data} pending={valuation.isPending} failed={valuation.isError}
          onRetry={() => void valuation.refetch()} />
      </div>
      <Tabs value={target.tab} onValueChange={(tab) => setTab(tab as MarketDetailTab)} activationMode="manual"
        className="flex min-h-0 flex-1 flex-col">
        <div className="shrink-0 px-4 sm:px-6">
          <MarketWorkspaceTabs label="标的详情" views={hasConstituents ? detailViews : singleInstrumentViews} />
        </div>
        <div key={inline ? undefined : target.tab}
          className={cn("min-w-0 px-4 py-4 sm:px-6", !inline && "min-h-0 flex-1 overflow-y-auto overscroll-contain")}>
          {query.isPlaceholderData ? <p role="status" className="mb-3 border-b pb-2 text-xs text-muted-foreground">
            正在更新图表与指标，暂显示上次读取结果。
          </p> : null}
          <TabsContent value="chart" className="mt-0 flex-col gap-3 data-[state=active]:flex">
            {!isEqual ? <div className="flex flex-wrap items-center gap-2">
              <MarketChartPeriodControl value={target.period} onChange={setPeriod} />
              {canAdjust ? <MarketChartAdjustmentControl value={adjustment} onChange={setAdjustment} /> : null}
            </div> : null}
            <MarketAdjustmentNotice status={adjustmentStatus} showRaw={() => setAdjustment("raw")} />
            {chartQuery.isPending || (equal.data?.status === "loading" && !last) ? <LoadingState>正在读取行情…</LoadingState> : null}
            {chartAvailable ? (
              <>
                {isEqual && equal.data?.pending_date ? <p role="status" className="text-sm text-muted-foreground">
                  {equal.data.status === "loading" ? "正在补齐" : "尚未核齐"} {equal.data.pending_date} 的股票行情与停牌记录。
                </p> : null}
                {target.kind === "equal-weight" ? <MarketChart rows={points} mode="close"
                  trendSettings={target.trend} onTrendChange={setTrend} viewport={target.viewports.day} />
                  : <MarketPriceChart key={`${target.symbol}:${adjustment}`} rows={chart.rows} mode={target.view} period={target.period}
                    priceDecimals={target.kind === "fund" ? 3 : 2} volumeUnit={target.kind === "fund" ? "份" : "股"}
                    onModeChange={setView} trendSettings={target.trend} onTrendChange={setTrend} history={chart.controls}
                    viewport={target.viewports[target.period]}
                    source={{ mode: "market", subject: { scope: "price", symbol: target.symbol, name: title, kind: target.kind,
                      adjustment, adjustmentAnchor: chart.head?.adjustment_anchor } }} />}

                <details className="min-w-0 border-t pt-3 text-sm" open={showRows}
                  onToggle={(event) => setShowRows(event.currentTarget.open)}>
                  <summary className="cursor-pointer font-medium">{detailLabel}</summary>
                  {isEqual ? <DataTable aria-label={detailLabel} className="whitespace-nowrap" containerClassName="mt-2 max-h-[min(45dvh,26rem)]"
                    headerClassName="sticky top-0 z-10 bg-muted" rows={points}
                    pageSize={15} initialSort={{ column: 0, direction: "descending" }} columns={[
                      { label: "日期", value: r => r.trade_date },
                      { label: "收盘点位", value: r => r.close, className: "text-right" },
                      { label: "涨跌幅", value: r => r.return_ratio, className: "text-right" },
                      { label: "有效样本", value: r => r.constituents, className: "text-right" },
                      { label: "全天停牌", value: r => r.suspended, className: "text-right" },
                    ]}>
                    {shown => shown.map(row => <TableRow key={row.trade_date}>
                      <TableCell>{row.trade_date}</TableCell>
                      <TableCell className="text-right">{formatMarketNumber(row.close)}</TableCell>
                      <TableCell className="text-right">{formatMarketPercent(row.return_ratio)}</TableCell>
                      <TableCell className="text-right">{row.constituents}</TableCell>
                      <TableCell className="text-right">{row.suspended}</TableCell>
                    </TableRow>)}
                  </DataTable> : <>
                    <DataTable key={target.period} aria-label={detailLabel} className="whitespace-nowrap" containerClassName="mt-2 max-h-[min(45dvh,26rem)]"
                    headerClassName="sticky top-0 z-10 bg-muted" rows={chart.rows}
                      pageSize={15} initialSort={{ column: 0, direction: "descending" }} columns={[
                        { label: "日期", value: r => r.trade_date },
                        { label: "开盘", value: r => r.open, className: "text-right" },
                        { label: "最高", value: r => r.high, className: "text-right" },
                        { label: "最低", value: r => r.low, className: "text-right" },
                        { label: "收盘", value: r => r.close, className: "text-right" },
                        { label: target.kind === "fund" ? "成交量（份）" : "成交量（股）", value: r => r.volume, className: "text-right" },
                        { label: "成交额", value: r => r.amount, className: "text-right" },
                      ]}>
                      {shown => shown.map(row => <TableRow key={row.trade_date}>
                        <TableCell>{row.trade_date}</TableCell>
                        <TableCell className="text-right">{formatInstrumentPrice(row.open, target.kind === "fund")}</TableCell>
                        <TableCell className="text-right">{formatInstrumentPrice(row.high, target.kind === "fund")}</TableCell>
                        <TableCell className="text-right">{formatInstrumentPrice(row.low, target.kind === "fund")}</TableCell>
                        <TableCell className="text-right">{formatInstrumentPrice(row.close, target.kind === "fund")}</TableCell>
                        <TableCell className="text-right">{row.volume?.toLocaleString("zh-CN") ?? "—"}</TableCell>
                        <TableCell className="text-right">{marketAmount(row.amount)}</TableCell>
                      </TableRow>)}
                    </DataTable>
                  </>}
                </details>
              </>
            ) : null}
            {!chartAvailable && !chartQuery.isPending && equal.data?.status !== "loading" ? (
              <EmptyState title={unconfigured ? "TuShare 数据源尚未启用" : chartIssue ? "行情暂不可用" : "所选周期暂无行情"}
                actionItems={unconfigured ? [{ href: "/data/sources", label: "查看数据源" }] : undefined} />
            ) : null}
            {chartIssue && !unconfigured ? <Button variant="outline" className="w-fit" size="sm"
              disabled={chartQuery.isFetching} onClick={() => void chartQuery.refetch()}>重新读取</Button> : null}
          </TabsContent>
          {hasConstituents ? <TabsContent value="constituents" className="mt-0">
            <InstrumentConstituentsPanel target={target} tradeDate={last?.trade_date}
              view={target.constituents} onChange={setConstituents} onOpen={onOpen} />
          </TabsContent> : null}
          <TabsContent value="profile" className="mt-0">
            <InstrumentProfilePanel target={target} profile={profile} quote={last} startDate={equal.data?.start_date} />
          </TabsContent>
          <TabsContent value="metrics" className="mt-0">
            {canAdjust ? <div className="mb-3 grid gap-2">
              <MarketChartAdjustmentControl value={adjustment} onChange={setAdjustment} />
              <MarketAdjustmentNotice status={adjustmentStatus} showRaw={() => setAdjustment("raw")} />
            </div> : null}
            <InstrumentMetricsPanel target={target} quote={isEqual ? last : chart.rows.at(-1)}
              quotes={isEqual ? points : chart.rows} trendQuery={trendQuery}
              analytics={isEqual ? equal.data?.analytics : chart.head?.analytics} loading={chartQuery.isPending}
              pricing={{ adjustment, adjustmentAnchor: chart.head?.adjustment_anchor }} />
          </TabsContent>
          <TabsContent value="factors" className="mt-0">
            <InstrumentFactorPanel target={target} quote={last} analytics={snapshot?.analytics} loading={query.isPending} />
          </TabsContent>
        </div>
      </Tabs>
    </>
  );
}
