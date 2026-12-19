"use client";

import { useStockLabel } from "@/features/market/stock-label";
import type { HistorySubject, HistoryDataset } from "@/features/metrics/metric-history";
import { metricPoints } from "@/features/metrics/metric-history-data";

import { useQuery } from "@tanstack/react-query";
import { ChartCandlestick, ChevronUp, ExternalLink, Layers, Maximize2, Minus, X } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { createContext, useContext, useRef, useState, type ReactNode } from "react";

import {
  WorkspaceDetailBody, WorkspaceDetailDescription, WorkspaceDetailDialogContent, WorkspaceDetailHeader,
  WorkspaceDetailIdentity, WorkspaceDetailTabs, WorkspaceDetailTitle,
} from "@/components/layout/workspace-detail-layout";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { DataTable } from "@/components/ui/data-table";
import { TableCell, TableRow } from "@/components/ui/table";
import { TabsContent } from "@/components/ui/tabs";
import { useSession } from "@/features/auth/session-context";
import { useIsMobile } from "@/hooks/use-mobile";
import { cn } from "@/lib/utils";

import {
  InstrumentConstituentsPanel, type ConstituentView,
  InstrumentFactorPanel, InstrumentMetricsPanel, InstrumentProfilePanel, type MarketQuote,
  sectorBoardDetailQuery, useInstrumentMarketDetail, type MarketInstrumentTarget,
  type StockGroupTarget,
} from "./instrument-market-panels";
import {
  formatMarketNumber, formatMarketPercent, marketChange,
  readMarketEqualWeight, readMarketHistoryPage, type BoardIndexWeighting, type MarketKind, type MarketPriceAdjustment,
} from "./market-monitor-client";
import { defaultMarketTrend, marketTrendQuery, type MarketTrendSettings } from "./market-trend-settings";
import { MarketPriceChart } from "./market-price-chart";
import { MarketStockGroupActions } from "./market-add-to-stock-group";
import { MarketFavoriteButton } from "./market-favorite-action";
import { useMarketChartHistory } from "./use-market-chart-history";
import { createMarketViewports, MarketChartPeriodControl, marketBarLabels, type MarketBarPeriod, type MarketMinutePeriod } from "./market-chart-period";
import { defaultMarketAdjustment, MarketAdjustmentNotice, MarketChartAdjustmentControl } from "./market-chart-adjustment";
import type { MarketChartDates, MarketChartViewportRef, WealthMarketPriceView } from "./wealth-market-chart-data";
import { EventReview } from "./event-review";
import { InstrumentQuoteSummary } from "./instrument-quote-summary";
import type { MarketSessionTiming } from "./market-session-refresh";
import { FutuMarketDepthLayout } from "./futu-market-depth";
import { beijingStockMessage, isBeijingExchangeIndex, isBeijingStock, stockListingLabel, unsupportedBoardMessage } from "./stock-listing";
import { MarketBoardHeader } from "./market-board-layout";
import { boardChartTarget, type SectorBoardTarget } from "./market-board-targets";
import { FutuMarketSessionBadge, FutuMinuteAvailabilityNote, FutuMinuteChart, useFutuMinuteAvailability, useFutuMinuteChartPreferences } from "./futu-minute-chart";

const MarketChart = dynamic(
  () => import("./wealth-market-chart").then((module) => module.WealthMarketChart),
  { ssr: false, loading: () => <LoadingState>正在打开图表…</LoadingState> },
);
const StockGroupMarketContent = dynamic(
  () => import("./stock-group-market-content").then((module) => module.StockGroupMarketContent),
  { loading: () => <><DialogTitle className="sr-only">自编指数</DialogTitle>
    <DialogDescription className="sr-only">正在打开自编指数详情</DialogDescription><LoadingState>正在打开自编指数详情…</LoadingState></> },
);

const detailTabs = { chart: "行情", constituents: "成分", profile: "资料", metrics: "指标", factors: "因子" } as const;
const marketMinute = new Intl.DateTimeFormat("zh-CN", { timeZone: "Asia/Shanghai", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
export type MarketDetailTab = keyof typeof detailTabs;
type WindowTarget = MarketInstrumentTarget | StockGroupTarget | SectorBoardTarget;
type WindowState = {
  event?: import("@/features/signals/context").EventContext;
  viewports: Record<MarketBarPeriod, MarketChartViewportRef>; period: MarketBarPeriod;
  view: WealthMarketPriceView; trend: MarketTrendSettings; tab: MarketDetailTab;
  constituents: ConstituentView;
  adjustment?: MarketPriceAdjustment;
  weighting?: BoardIndexWeighting;
  minuteMode?: MarketMinutePeriod | null;
};
type MarketWindow = WindowTarget & WindowState;
type MarketWindowPreferences = Pick<MarketWindow, "viewports" | "period" | "view" | "trend" | "tab" | "constituents" | "adjustment" | "minuteMode">;
const detailViews = Object.entries(detailTabs).map(([value, label]) => ({ value, label }));
const singleInstrumentViews = detailViews.filter(({ value }) => value !== "constituents");
const initialWindow = <Target extends WindowTarget,>(target: Target & Partial<WindowState>): Target & WindowState =>
  ({ viewports: createMarketViewports(), period: "day", view: "price", trend: defaultMarketTrend, tab: "chart", constituents: { keyword: "", page: 0 }, ...target });
const keyOf = (target: WindowTarget) =>
  `${target.kind === "board" ? `${target.kind}:${target.boardKind}` : target.kind}:${target.symbol}`;
const MarketWindowsContext = createContext<{
  windows: MarketWindow[];
  activeKey?: string;
  open: (target: WindowTarget & Partial<WindowState>, tab?: MarketDetailTab) => void;
  remove: (target: WindowTarget) => void;
} | null>(null);

export const useInstrumentMarketDialog = () => useContext(MarketWindowsContext);

export function InstrumentMarketProvider({ children }: { children: ReactNode }) {
  const { accessToken, user } = useSession();
  const [current, setCurrent] = useState<MarketWindow>();
  const [windows, setWindows] = useState<MarketWindow[]>([]);
  const [focusTarget, setFocusTarget] = useState<string>();
  const opener = useRef<HTMLElement | null>(null);
  const noticeOpener = useRef<HTMLElement | null>(null);
  const [notice, setNotice] = useState<{ title: string; name: string; symbol: string }>();
  const board = current?.kind === "board" ? current : undefined;
  const boardDetail = useQuery({
    ...sectorBoardDetailQuery(accessToken, user?.id, board),
    enabled: Boolean(accessToken && board && !board.index),
  });
  const index = board?.index ?? boardDetail.data?.board_index;
  const chartWindow = current?.kind === "board"
    ? index && { ...current, ...boardChartTarget(current, index) }
    : current;

  function open(target: WindowTarget & Partial<WindowState>, tab?: MarketDetailTab) {
    const message = target.kind === "stock" && isBeijingStock(target.symbol, target.listing_board)
      ? beijingStockMessage
      : target.kind === "index" && isBeijingExchangeIndex(target.symbol) ? unsupportedBoardMessage : undefined;
    if (message) {
      noticeOpener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      setNotice({ title: message, name: target.name, symbol: target.symbol });
      return;
    }
    if (!current) opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const existing = windows.find((item) => keyOf(item) === keyOf(target));
    const previous = current && keyOf(current) !== keyOf(target) ? current : undefined;
    const next = !existing ? initialWindow(target)
      : existing.kind === "stock" ? { ...existing, listing_board: target.listing_board ?? existing.listing_board }
        : existing.kind === "board" && target.kind === "board"
          ? { ...existing, name: target.name, index: target.index ?? existing.index }
          : { ...existing, name: target.name };
    setCurrent({ ...next, event: target.event, tab: tab ?? target.tab ?? (target.kind === "board" ? "chart" : next.tab) });
    setWindows((items) => (previous ? [...items, previous] : items).filter((item) => keyOf(item) !== keyOf(target)));
    setFocusTarget(previous ? keyOf(previous) : undefined);
  }

  function remove(target: WindowTarget) {
    setWindows((items) => items.filter((item) => keyOf(item) !== keyOf(target)));
  }

  function minimize() {
    if (!current) return;
    setWindows((items) => [...items, current]);
    setFocusTarget(keyOf(current));
    setCurrent(undefined);
  }

  const switcher = windows.length ? <MarketWindowSwitcher windows={windows} onSelect={open} /> : null;
  return (
    <MarketWindowsContext.Provider value={{ windows, open, remove, activeKey: current && keyOf(current) }}>
      {children}
      <Dialog open={Boolean(current)} onOpenChange={(isOpen) => !isOpen && setCurrent(undefined)}>
        <WorkspaceDetailDialogContent
          onCloseAutoFocus={(event) => {
            event.preventDefault();
            const dockButton = focusTarget ? document.getElementById(`market-dock-${focusTarget}`) : null;
            (dockButton ?? (opener.current?.isConnected ? opener.current : document.getElementById("main-content")))?.focus();
          }}>
          {current?.kind === "stock" && current.event ?
            <EventReview key={current.symbol + current.event.day} symbol={current.symbol} name={current.name}
              event={current.event} close={() => setCurrent(undefined)}
              latest={() => setCurrent(initialWindow({ kind: "stock", symbol: current.symbol, name: current.name, listing_board: current.listing_board }))} />
            : current && chartWindow ? (chartWindow.kind === "stock-group" || chartWindow.kind === "board-index" ? <StockGroupMarketContent key={keyOf(current)}
            target={chartWindow} period={current.period} trend={current.trend} tab={current.tab} weighting={current.weighting ?? "equal"}
            viewports={current.viewports} constituents={current.constituents} tabs={detailViews} minimize={minimize} switcher={switcher}
            setPeriod={(period) => setCurrent({ ...current, period })}
            setTrend={(trend) => setCurrent({ ...current, trend })}
            setWeighting={(weighting) => setCurrent({ ...current, weighting })}
            setTab={(tab) => setCurrent({ ...current, tab })}
            setConstituents={(constituents) => setCurrent({ ...current, constituents })} onOpen={open} /> : (
            <InstrumentMarketContent key={keyOf(current)} target={chartWindow} minimize={minimize} onNavigate={() => setCurrent(undefined)}
              switcher={switcher}
              setView={(view) => setCurrent({ ...current, view })}
              setPeriod={(period) => setCurrent({ ...current, period, minuteMode: null })}
              setMinuteMode={(minuteMode) => setCurrent({ ...current, minuteMode })}
              setAdjustment={(adjustment) => setCurrent({ ...current, adjustment })}
              setTrend={(trend) => setCurrent({ ...current, trend })}
              setTab={(tab) => setCurrent({ ...current, tab })}
              setConstituents={(constituents) => setCurrent({ ...current, constituents })}
              onOpen={open} />
          )) : board ? <>
            <WorkspaceDetailHeader>
              <WorkspaceDetailIdentity className="gap-3 pr-20">
                <WorkspaceDetailTitle data-market-window-heading tabIndex={-1}>{board.name}</WorkspaceDetailTitle>
                <WorkspaceDetailDescription>板块行情</WorkspaceDetailDescription>
                {switcher}
              </WorkspaceDetailIdentity>
              <Button variant="ghost" size="icon" className="absolute right-12 top-2 size-8 sm:top-3" onClick={minimize}
                aria-label="缩小到行情停靠栏" title="缩小到行情停靠栏"><Minus aria-hidden="true" /></Button>
            </WorkspaceDetailHeader>
            <div className="p-3 sm:p-4">
              {boardDetail.isFetching ? <LoadingState>正在读取板块指数…</LoadingState> : <EmptyState
                title={boardDetail.data?.status === "unconfigured" ? "TuShare 数据源尚未启用" : "暂时无法读取板块指数"}
                action={<Button variant="outline" size="sm" onClick={() => void boardDetail.refetch()}>重试</Button>} />}
            </div>
          </> : null}
        </WorkspaceDetailDialogContent>
      </Dialog>
      <Dialog open={Boolean(notice)} onOpenChange={(open) => { if (!open) setNotice(undefined); }}>
        {notice ? <DialogContent size="compact" onCloseAutoFocus={(event) => {
          if (noticeOpener.current?.isConnected) {
            event.preventDefault();
            noticeOpener.current.focus();
          }
        }}>
          <DialogHeader>
            <DialogTitle>{notice.title}</DialogTitle>
            <DialogDescription>{notice.name === notice.symbol ? notice.symbol : `${notice.name} · ${notice.symbol}`}</DialogDescription>
          </DialogHeader>
        </DialogContent> : null}
      </Dialog>
    </MarketWindowsContext.Provider>
  );
}

function MarketWindowSwitcher({ windows, onSelect }: {
  windows: MarketWindow[]; onSelect: (target: MarketWindow) => void;
}) {
  const stockLabel = useStockLabel();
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
            <span className="min-w-0 break-words">{item.kind === "stock" && item.name === item.symbol ? stockLabel(item.symbol) : item.name}</span>
            {item.symbol !== item.name && item.kind !== "equal-weight" && item.kind !== "stock-group" ?
              <span className="shrink-0 text-xs tabular-nums text-muted-foreground">{item.symbol}</span> : null}
          </Button>
        </li>)}
      </ul>
    </PopoverContent>
  </Popover>;
}

export function MarketDock() {
  const stockLabel = useStockLabel();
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
                    <span className="truncate leading-5">{target.kind === "stock" && target.name === target.symbol ? stockLabel(target.symbol) : target.name}</span>
                    {target.kind !== "equal-weight" && target.kind !== "stock-group" && target.name !== target.symbol ?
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

export function InlineInstrumentMarket({ target, dayContext, chartPeriod, onChartPeriodChange, showIdentity = true }: {
  target: MarketInstrumentTarget;
  showIdentity?: boolean;
  dayContext?: (day: string) => ReactNode;
  chartPeriod?: MarketBarPeriod;
  onChartPeriodChange?: (period: MarketBarPeriod) => void;
}) {
  const details = useInstrumentMarketDialog();
  const stockLabel = useStockLabel();
  const [preferences, setPreferences] = useState<MarketWindowPreferences>(() => initialWindow(target));
  const view = { ...preferences, ...target, period: chartPeriod ?? preferences.period };

  if (target.kind === "stock" && isBeijingStock(target.symbol, target.listing_board)) {
    return <EmptyState title={beijingStockMessage}>{stockLabel(target.symbol, target.name)}</EmptyState>;
  }
  if (target.kind === "index" && isBeijingExchangeIndex(target.symbol)) {
    return <EmptyState title={unsupportedBoardMessage}>{target.symbol}</EmptyState>;
  }
  return <InstrumentMarketContent key={keyOf(target)} target={view} dayContext={dayContext} inline showIdentity={showIdentity}
    expand={details ? () => details.open({ ...view, viewports: createMarketViewports(view.viewports) }) : undefined}
    setView={(mode) => setPreferences((current) => ({ ...current, view: mode }))}
    setPeriod={(period) => {
      setPreferences((current) => ({ ...current, period, minuteMode: null }));
      onChartPeriodChange?.(period);
    }}
    setMinuteMode={(minuteMode) => setPreferences((current) => ({ ...current, minuteMode }))}
    setAdjustment={(adjustment) => setPreferences((current) => ({ ...current, adjustment }))}
    setTrend={(trend) => setPreferences((current) => ({ ...current, trend }))}
    setTab={(tab) => setPreferences((current) => ({ ...current, tab }))}
    setConstituents={(constituents) => setPreferences((current) => ({ ...current, constituents }))}
    onOpen={details?.open ?? (() => {})} />;
}

function useInstrumentChartHistory(accessToken: string | null | undefined, userId: string | undefined,
  target: MarketInstrumentTarget & WindowState, period: MarketBarPeriod, adjustment: MarketPriceAdjustment,
  { enabled, active, prefetch, liveDay, summaryOnly = false, visibleThrough, session }: {
    enabled: boolean; active: boolean; prefetch: boolean; liveDay: boolean;
    summaryOnly?: boolean;
    visibleThrough?: string; session?: MarketSessionTiming;
  },
) {
  const trendQuery = marketTrendQuery(target.trend);
  return useMarketChartHistory({
    queryKey: ["market-monitor-history", userId, target.kind, target.symbol, summaryOnly ? null : trendQuery,
      period, adjustment, liveDay, summaryOnly],
    async fetchPage(before, signal, anchor) {
      const page = await readMarketHistoryPage(accessToken!, target.kind as MarketKind, target.symbol, before, signal,
        summaryOnly ? undefined : trendQuery, period, { adjustment, anchor, liveDay, summaryOnly });
      if (before && ["delayed", "unavailable", "unconfigured"].includes(page.status)) throw new Error("历史行情暂不可用。");
      return page;
    },
    enabled: Boolean(accessToken) && enabled,
    prefetch: active && prefetch,
    refreshHead: active && liveDay,
    visibleThrough,
    session,
  });
}

function InstrumentMarketContent({ target, dayContext, inline = false, showIdentity = true, expand, minimize, switcher, setView, setTrend, setPeriod, setMinuteMode, setAdjustment, onNavigate,
  setTab, setConstituents, onOpen }: {
  dayContext?: (day: string) => ReactNode;
  target: MarketInstrumentTarget & WindowState; inline?: boolean; showIdentity?: boolean; expand?: () => void; minimize?: () => void;
  onNavigate?: () => void;
  setView: (view: WealthMarketPriceView) => void;
  setPeriod: (period: MarketBarPeriod) => void;
  setMinuteMode: (mode: MarketMinutePeriod | null) => void;
  setAdjustment: (adjustment: MarketPriceAdjustment) => void;
  setTrend: (trend: MarketTrendSettings) => void;
  setTab: (tab: MarketDetailTab) => void;
  setConstituents: (view: ConstituentView) => void;
  onOpen: (target: MarketInstrumentTarget | SectorBoardTarget) => void;
  switcher?: ReactNode;
}) {
  const isMobile = useIsMobile();
  const { accessToken, user } = useSession();
  const activeWindow = useInstrumentMarketDialog()?.activeKey;
  const [showRows, setShowRows] = useState(false);
  const [longVisible, setLongVisible] = useState<{ period: MarketBarPeriod; end: string }>();
  const visibleThrough = longVisible?.period === target.period ? longVisible.end : undefined;
  const observeLongDates = ({ end }: MarketChartDates) => setLongVisible((previous) =>
    previous?.period === target.period && previous.end === end ? previous : { period: target.period, end });

  const minutePreferences = useFutuMinuteChartPreferences();
  const minuteMode = target.minuteMode ?? null;
  const isEqual = target.kind === "equal-weight";
  const canAdjust = target.kind === "stock" || target.kind === "fund";
  const adjustment = canAdjust ? target.adjustment ?? defaultMarketAdjustment(target.kind) : "raw";
  const hasConstituents = isEqual || target.kind === "index";
  const trendQuery = marketTrendQuery(target.trend);
  const daySelected = target.period === "day";
  const chartPeriod = target.tab === "metrics" ? "day" : target.period;
  const usesRawDay = chartPeriod === "day" && adjustment === "raw";
  const showChart = target.tab === "chart";
  const panelActive = !inline || !activeWindow;
  const chartActive = showChart && panelActive;
  const futu = useFutuMinuteAvailability(target.symbol, target.kind === "equal-weight" ? undefined : target.kind,
    { enabled: chartActive && !isEqual });
  const session = futu.data?.session;
  const minuteSymbol = futu.data?.symbol;
  const minuteKind = futu.data?.kind;
  const showMinute = Boolean(minuteMode && minuteSymbol && minuteKind);
  const showLongChart = showChart && !showMinute;
  const history = useInstrumentChartHistory(accessToken, user?.id, target, "day", "raw", {
    enabled: panelActive && !isEqual && (!showLongChart || usesRawDay || target.symbol === "881001.WI"),
    active: chartActive, prefetch: showLongChart && usesRawDay,
    liveDay: chartActive && (showMinute || showLongChart && usesRawDay),
    summaryOnly: showChart && showMinute, visibleThrough: showMinute ? undefined : visibleThrough, session,
  });
  const projection = useInstrumentChartHistory(accessToken, user?.id, target, chartPeriod, adjustment, {
    enabled: panelActive && !isEqual && !usesRawDay && (showLongChart || target.tab === "metrics"),
    active: chartActive && showLongChart, prefetch: true, liveDay: chartActive && showLongChart && !usesRawDay, visibleThrough, session,
  });
  const chart = usesRawDay ? history : projection;
  const liveVolume = daySelected && chartActive && showLongChart ? chart.head?.live_daily : undefined;
  const volumeForecast = useQuery({
    queryKey: ["market-volume-forecast", user?.id, target.kind, target.symbol, liveVolume?.observed_at],
    enabled: Boolean(accessToken && liveVolume && !liveVolume.delayed && (liveVolume.raw_bar.volume ?? 0) > 0),
    queryFn: async ({ signal }) => (await readMarketHistoryPage(
      accessToken!, target.kind as MarketKind, target.symbol, null, signal, undefined, "day",
      { liveDay: true, summaryOnly: true, includeVolumeForecast: true },
    )).volume_forecast ?? null,
    placeholderData: (previous, query) => query?.queryKey[1] === user?.id &&
      query?.queryKey[2] === target.kind && query?.queryKey[3] === target.symbol &&
      previous?.trade_date === liveVolume?.trade_date ? previous : undefined,
    staleTime: Infinity,
    retry: false,
  });
  const equal = useQuery({
    queryKey: ["market-monitor-equal", user?.id, trendQuery],
    queryFn: ({ signal }) => readMarketEqualWeight(accessToken!, signal, trendQuery),
    enabled: Boolean(accessToken) && isEqual,
    staleTime: 20_000,
    placeholderData: (previous, query) => query?.queryKey[1] === user?.id ? previous : undefined,
    refetchInterval: (query) => query.state.data?.status === "loading" ? 2_000 : 300_000,
    retry: false,
  });
  const quoteHistory = showLongChart ? chart : history;
  const query = isEqual ? equal : quoteHistory;
  const chartQuery = isEqual ? equal : chart;
  const snapshot = isEqual ? equal.data : quoteHistory.head;
  const valuation = useInstrumentMarketDetail(target, "metrics",
    target.kind === "stock" || (target.kind === "index" && target.symbol !== "881001.WI"));
  const profile = useInstrumentMarketDetail(target, "profile", target.tab === "profile" || target.name === target.symbol ||
    (target.kind === "stock" && !target.listing_board));
  const name = profile.data?.fields?.find((field) => field.code === "name")?.value;
  const stockLabel = useStockLabel();
  const supplied = target.name === target.symbol && typeof name === "string" ? name : target.name;
  const title = target.kind === "stock" ? stockLabel(target.symbol, supplied, "CN", "name") : supplied;
  const quoteHref = target.kind === "stock" || target.kind === "fund"
    ? `/market/instruments?kind=${target.kind}&symbol=${encodeURIComponent(target.symbol)}#quotes` : undefined;
  const bars = history.rows;
  const points = equal.data?.rows ?? [];
  const liveChart = showLongChart ? chart.head?.live_daily : undefined;
  const liveQuote = showChart ? quoteHistory.head?.live_daily : undefined;
  const livePeriod = showLongChart ? chart.head?.live_period : undefined;
  const currentDaily = quoteHistory.head?.latest_daily;
  const latestBar = liveQuote?.raw_bar ?? currentDaily ?? bars.at(-1);
  const last = isEqual ? points.at(-1) : latestBar;
  const source = isEqual ? "WealthQuant · TuShare" : liveQuote ? "富途" : quoteHistory.head?.source ?? profile.data?.source;
  const issue = (query.isError && !quoteHistory.controls.failed) || quoteHistory.head?.status === "unavailable" || equal.data?.status === "incomplete";
  const unconfigured = snapshot?.status === "unconfigured";
  const chartIssue = (chartQuery.isError && !chart.controls.failed) || (!isEqual && chart.head?.status === "unavailable") || (isEqual && issue);
  const chartAvailable = (isEqual ? points : chart.rows).length > 0;
  const adjustmentStatus = chart.data?.pages.some((page) => page.adjustment_status === "partial")
    ? "partial" : chart.head?.adjustment_status;
  const liveObservation = livePeriod ?? liveChart;
  const marketOpen = !futu.isError && (futu.data?.market_open ?? liveObservation?.market_open);
  const penultimate = chart.head?.rows.at(-2)?.trade_date;
  const followingLatest = !visibleThrough || !penultimate || visibleThrough >= penultimate;
  const quoteStatus = !last ? null : liveQuote
    ? liveQuote.delayed || quoteHistory.liveRefreshFailed ? "更新延迟" : null
    : snapshot?.status === "delayed" || (query.isError && !quoteHistory.controls.failed) ? "上次可用行情"
      : isEqual && equal.data?.status === "incomplete" ? "快照待核验" : null;
  const detailLabel = daySelected ? "交易日明细" : `${marketBarLabels[target.period]}明细`;
  const subtitle = [
    target.kind === "equal-weight" ? "等权指数" : target.symbol,
    target.board ? "正式指数" : target.kind === "stock"
      ? stockListingLabel(target.symbol, profile.data?.listing_board ?? target.listing_board) || "A 股"
      : { index: "指数", fund: "场内基金", "equal-weight": "系统计算" }[target.kind],
    target.board?.index?.name !== title ? target.board?.index?.name : undefined,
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
    ? <MarketStockGroupActions key={target.symbol} symbol={target.symbol} name={title} iconOnly={!inline && isMobile} onNavigate={onNavigate} />
    : <MarketFavoriteButton target={{ kind: target.board?.boardKind ?? target.kind, symbol: target.board?.symbol ?? target.symbol, name: title }}
      iconOnly={!inline && isMobile} />;

  return (
    <>
      {inline && showIdentity ? <MarketBoardHeader title={title} description={subtitle} actions={<>
        {chartActive ? <FutuMarketSessionBadge availability={futu} /> : null}
        {addToGroup}
        {expand ? <Button variant="outline" size="sm" className="shrink-0 max-sm:size-8 max-sm:p-0"
          aria-label="弹出详情" onClick={expand}><Maximize2 aria-hidden="true" /><span className="hidden sm:inline">弹出详情</span></Button> : null}
      </>} /> : null}
      <WorkspaceDetailHeader>
        {!inline ? <>
          <WorkspaceDetailIdentity className={cn("mb-1 pr-20", switcher && "sm:pr-52")}>
            <WorkspaceDetailTitle data-market-window-heading tabIndex={-1}>{title}</WorkspaceDetailTitle>
            {showChart ? <FutuMarketSessionBadge availability={futu} /> : null}
            <WorkspaceDetailDescription className="max-sm:sr-only">{subtitle}</WorkspaceDetailDescription>
            {target.kind !== "equal-weight" ? <span aria-hidden="true" className="whitespace-nowrap text-xs text-muted-foreground sm:hidden">{target.symbol}</span> : null}
            {quoteHref ? <Button asChild variant="ghost" size="sm" className="h-7 px-2 text-xs max-sm:size-7 max-sm:p-0">
              <Link href={quoteHref} prefetch={false} onNavigate={onNavigate} aria-label="在行情页查看" title="在行情页查看">
                <ExternalLink aria-hidden="true" className="sm:hidden" /><span className="hidden sm:inline">在行情页查看</span>
              </Link>
            </Button> : null}
            {addToGroup}
          </WorkspaceDetailIdentity>
          {switcher ? <div className="mt-2 sm:absolute sm:right-24 sm:top-3 sm:mt-0">{switcher}</div> : null}
          <Button variant="ghost" size="icon" className="absolute right-12 top-2 size-8 sm:top-3"
            onClick={minimize} aria-label="缩小到行情停靠栏" title="缩小到行情停靠栏">
            <Minus aria-hidden="true" />
          </Button>
        </> : null}
        <InstrumentQuoteSummary target={{ ...target, name: title }} bar={latestBar} quote={last} subject={subject}
          quoteMethod={liveQuote?.method}
          quoteStatus={quoteStatus ?? null} valuation={valuation.data} pending={valuation.isPending} failed={valuation.isError}
          onRetry={() => void valuation.refetch()} />
      </WorkspaceDetailHeader>
      <WorkspaceDetailTabs label="标的详情" views={hasConstituents ? detailViews : singleInstrumentViews}
        value={target.tab} onValueChange={(tab) => setTab(tab as MarketDetailTab)} inline={inline}>
        <WorkspaceDetailBody key={inline ? undefined : target.tab} inline={inline}
          className={cn(showChart && "py-2", !inline && showChart && "flex flex-col")}>
          {query.isPlaceholderData ? <p role="status" className="mb-3 border-b pb-2 text-xs text-muted-foreground">
            正在更新图表与指标，暂显示上次读取结果。
          </p> : null}
          <TabsContent value="chart" className={cn("mt-0 min-w-0 flex-col gap-2 data-[state=active]:flex", !inline && "flex-1")}>
            {!isEqual ? <div className="flex shrink-0 flex-wrap items-center gap-x-2 gap-y-1">
              <MarketChartPeriodControl value={target.period} onChange={setPeriod} compact
                minutes={{ value: showMinute ? minuteMode : null, onChange: setMinuteMode, disabled: !minuteSymbol || !minuteKind }} />
              {canAdjust ? <MarketChartAdjustmentControl value={adjustment} onChange={setAdjustment} compact /> : null}
              {inline && !showIdentity && chartActive ? <FutuMarketSessionBadge availability={futu} /> : null}
              <FutuMinuteAvailabilityNote availability={futu} />
            </div> : null}
            <FutuMarketDepthLayout symbol={minuteSymbol ?? undefined} kind={minuteKind ?? undefined} active={chartActive} session={session}>
            {showChart && minuteMode && minuteSymbol && minuteKind ?
              <FutuMinuteChart key={minuteSymbol} symbol={minuteSymbol} kind={minuteKind} mode={minuteMode}
                onModeChange={setMinuteMode} adjustment={adjustment} showRaw={() => setAdjustment("raw")}
                trend={target.trend} onTrendChange={setTrend} preferences={minutePreferences}
                details={{ open: showRows, onOpenChange: setShowRows }} fitViewport={!inline} active={chartActive} session={session} /> : <>
            {liveObservation ? <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
              <p role="status" className="text-xs text-muted-foreground">
                {liveChart?.method === "futu_daily" ? "富途日 K · 等待 TuShare 日线" :
                  <>动态{marketBarLabels[target.period]} · 富途读取于 <time dateTime={liveObservation.observed_at}>
                    {marketMinute.format(new Date(liveObservation.observed_at))}
                  </time>{marketOpen ? followingLatest ? " · 每分钟更新" : " · 回到最新行情后更新" : ""}</>}
                {!livePeriod && liveChart?.estimated_adjustment ? " · 按最近确认日估算复权" : ""}
                {liveObservation.delayed || chart.liveRefreshFailed ? " · 更新延迟，显示上次行情" : ""}
              </p>
              {!livePeriod && liveChart?.raw_only ? <Button type="button" variant="outline" size="sm" className="h-7 px-2 text-xs"
                onClick={() => setAdjustment("raw")}>切换不复权查看盘中行情</Button> : null}
            </div> : null}
            {chart.head?.adjustment_pending_on ? <p role="status" className="text-xs text-muted-foreground">
              {chart.head.adjustment_pending_on} 的 TuShare 日 K 已更新，复权因子待发布。可切换到不复权查看。
            </p> : null}
            <MarketAdjustmentNotice status={adjustmentStatus} showRaw={() => setAdjustment("raw")} />
            {chartQuery.isPending || (equal.data?.status === "loading" && !last) ? <LoadingState>正在读取行情…</LoadingState> : null}
            {chartAvailable ? (
              <>
                {isEqual && equal.data?.pending_date ? <p role="status" className="text-sm text-muted-foreground">
                  {equal.data.status === "loading" ? "正在补齐" : "尚未核齐"} {equal.data.pending_date} 的股票行情与停牌记录。
                </p> : null}
                {target.kind === "equal-weight" ? <MarketChart rows={points} mode="close" fitViewport={!inline}
                  trendSettings={target.trend} onTrendChange={setTrend} viewport={target.viewports.day} />
                  : <MarketPriceChart dayContext={dayContext} key={`${target.symbol}:${adjustment}`} rows={chart.rows} mode={target.view} period={target.period}
                    fitViewport={!inline} followLatest={chartActive && followingLatest}
                    volumeForecast={liveVolume && !liveVolume.delayed ? volumeForecast.data : undefined}
                    priceDecimals={target.kind === "fund" ? 3 : 2} volumeUnit={target.kind === "fund" ? "份" : "股"}
                    onModeChange={setView} trendSettings={target.trend} onTrendChange={setTrend} history={chart.controls}
                    viewport={target.viewports[target.period]} onVisibleDatesChange={observeLongDates}
                    details={{ label: detailLabel, open: showRows, onOpenChange: setShowRows }}
                    source={{ mode: "market", subject: { scope: "price", symbol: target.symbol, name: title, kind: target.kind,
                      adjustment, adjustmentAnchor: chart.head?.adjustment_anchor } }} />}

                {isEqual ? <details className="min-w-0 shrink-0 border-t pt-1.5 text-xs" open={showRows}
                  onToggle={(event) => setShowRows(event.currentTarget.open)}>
                  <summary className="cursor-pointer font-medium">{detailLabel}</summary>
                  <DataTable aria-label={detailLabel} className="whitespace-nowrap" containerClassName="mt-2 max-h-[min(45dvh,26rem)]"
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
                  </DataTable>
                </details> : null}
              </>
            ) : null}
            {!chartAvailable && !chartQuery.isPending && equal.data?.status !== "loading" ? (
              <EmptyState title={unconfigured ? "TuShare 数据源尚未启用" : chartIssue ? "行情暂不可用" : "所选周期暂无行情"}
                actionItems={unconfigured ? [{ href: "/data/sources", label: "查看数据源" }] : undefined} />
            ) : null}
            {chartIssue && !unconfigured ? <Button variant="outline" className="w-fit" size="sm"
              disabled={chartQuery.isFetching} onClick={() => void chartQuery.refetch()}>重新读取</Button> : null}
            </>}
            </FutuMarketDepthLayout>
          </TabsContent>
          {hasConstituents ? <TabsContent value="constituents" className="mt-0">
            <InstrumentConstituentsPanel target={target.board ?? target} tradeDate={last?.trade_date}
              view={target.constituents} onChange={setConstituents} onOpen={onOpen} />
          </TabsContent> : null}
          <TabsContent value="profile" className="mt-0">
            <InstrumentProfilePanel target={target} profile={profile} quote={last} startDate={equal.data?.start_date} onOpen={onOpen} />
          </TabsContent>
          <TabsContent value="metrics" className="mt-0">
            <p className="mb-2 text-xs text-muted-foreground">技术指标 · 最新日线 {(isEqual ? last : chart.rows.at(-1))?.trade_date ?? "待核对"}
              {chart.head?.adjustment_anchor && adjustment !== "raw" ? " · 复权基准日 " + chart.head.adjustment_anchor : ""}</p>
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
            <p className="mb-2 text-xs text-muted-foreground">价格因子 · 最新{canAdjust ? "不复权" : ""}日线 {last?.trade_date ?? "待核对"}</p>
            <InstrumentFactorPanel target={target} quote={last} analytics={snapshot?.analytics} loading={query.isPending} />
          </TabsContent>
        </WorkspaceDetailBody>
      </WorkspaceDetailTabs>
    </>
  );
}
