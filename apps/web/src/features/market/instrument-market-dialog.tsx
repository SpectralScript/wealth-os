"use client";

import { useQuery } from "@tanstack/react-query";
import { ChartCandlestick, ChevronUp, Maximize2, Minus, X } from "lucide-react";
import dynamic from "next/dynamic";
import { createContext, useContext, useRef, useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent } from "@/components/ui/tabs";
import { useSession } from "@/features/auth/session-context";
import { cn } from "@/lib/utils";

import {
  InstrumentFactorPanel, InstrumentMetricsPanel, InstrumentProfilePanel,
  marketAmount, useInstrumentMarketDetail, type MarketInstrumentTarget,
} from "./instrument-market-panels";
import {
  formatMarketNumber, formatMarketPercent, marketChange, marketTone,
  readMarketEqualWeight, readMarketSeries, type MarketKind, type MarketPeriod,
} from "./market-monitor-client";
import { defaultMarketTrend, marketTrendQuery, type MarketTrendSettings } from "./market-trend-settings";
import { MarketWorkspaceTabs } from "./market-workspace-layout";
import type { WealthMarketPriceView } from "./wealth-market-chart-data";

const MarketChart = dynamic(
  () => import("./wealth-market-chart").then((module) => module.WealthMarketChart),
  { ssr: false, loading: () => <LoadingState>正在打开图表…</LoadingState> },
);

const detailTabs = { chart: "行情", profile: "资料", metrics: "指标", factors: "因子" } as const;
export type MarketDetailTab = keyof typeof detailTabs;
type MarketWindow = MarketInstrumentTarget & {
  period: MarketPeriod; view: WealthMarketPriceView; trend: MarketTrendSettings; tab: MarketDetailTab;
};
const detailViews = Object.entries(detailTabs).map(([value, label]) => ({ value, label }));
const initialWindow = (target: MarketInstrumentTarget & Partial<MarketWindow>): MarketWindow =>
  ({ period: 120, view: "price", trend: defaultMarketTrend, tab: "chart", ...target });
const keyOf = ({ kind, symbol }: MarketInstrumentTarget) => `${kind}:${symbol}`;
const periodLabels = { 30: "近 1 月", 120: "近 4 月", 365: "近 1 年" } as const;
const fundPrice = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 3, maximumFractionDigits: 3 });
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
    opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const existing = windows.find((item) => keyOf(item) === keyOf(target));
    const previous = current && keyOf(current) !== keyOf(target) ? current : undefined;
    const next = existing ?? initialWindow(target);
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
        <DialogContent className="flex h-[min(94dvh,62rem)] w-[calc(100%-1rem)] max-w-[88rem] min-w-0 flex-col gap-0 overflow-hidden p-0"
          onCloseAutoFocus={(event) => {
            event.preventDefault();
            const dockButton = focusTarget ? document.getElementById(`market-dock-${focusTarget}`) : null;
            (dockButton ?? (opener.current?.isConnected ? opener.current : document.getElementById("main-content")))?.focus();
          }}>
          {current ? (
            <InstrumentMarketContent key={keyOf(current)} target={current} minimize={minimize}
              setPeriod={(period) => setCurrent({ ...current, period })}
              setView={(view) => setCurrent({ ...current, view })}
              setTrend={(trend) => setCurrent({ ...current, trend })}
              setTab={(tab) => setCurrent({ ...current, tab })}
              onOpen={open} />
          ) : null}
        </DialogContent>
      </Dialog>
    </MarketWindowsContext.Provider>
  );
}

export function MarketDock() {
  const context = useInstrumentMarketDialog();
  if (!context?.windows.length) return null;

  return (
    <aside aria-label="行情停靠栏" data-market-dock className="order-first min-w-0 xl:sticky xl:top-24 xl:order-last xl:w-48 xl:shrink-0">
      <Card>
        <CardHeader className="flex-row items-center gap-2 px-3 py-2.5">
          <ChartCandlestick aria-hidden="true" className="size-4 text-primary" />
          <CardTitle asChild className="text-sm"><h2>行情停靠栏</h2></CardTitle>
        </CardHeader>
        <CardContent className="px-2 pb-2 pt-0 sm:px-2 sm:pb-2">
          <ul className="flex max-h-[65dvh] gap-1 overflow-auto xl:flex-col">
            {context.windows.map((target) => (
              <li key={keyOf(target)} className="flex shrink-0 items-center gap-0.5 border-t border-border/70">
                <Button id={`market-dock-${keyOf(target)}`} variant="ghost" size="sm"
                  className="h-auto min-w-0 flex-1 justify-start px-2 py-1.5 text-left"
                  aria-label={`恢复 ${target.name}`} onClick={() => context.open(target)}>
                  <span className="grid gap-0.5">
                    <span className="truncate leading-5">{target.name}</span>
                    {target.kind !== "equal-weight" ? <span className="text-xs font-normal text-muted-foreground">{target.symbol}</span> : null}
                  </span>
                  <ChevronUp className="ml-auto hidden text-muted-foreground xl:block" aria-hidden="true" />
                </Button>
                <Button variant="ghost" size="icon" className="size-7 shrink-0"
                  aria-label={`移除 ${target.name}`} onClick={() => context.remove(target)}>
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

export function InlineInstrumentMarket({ target }: { target: MarketInstrumentTarget }) {
  const details = useInstrumentMarketDialog();
  const [view, setView] = useState(() => initialWindow(target));

  return <InstrumentMarketContent target={view} inline
    expand={details ? () => details.open(view) : undefined}
    setPeriod={(period) => setView((current) => ({ ...current, period }))}
    setView={(mode) => setView((current) => ({ ...current, view: mode }))}
    setTrend={(trend) => setView((current) => ({ ...current, trend }))}
    setTab={(tab) => setView((current) => ({ ...current, tab }))}
    onOpen={details?.open ?? (() => {})} />;
}

function InstrumentMarketContent({ target, inline = false, expand, minimize, setPeriod, setView, setTrend, setTab, onOpen }: {
  target: MarketWindow; inline?: boolean; expand?: () => void; minimize?: () => void; setPeriod: (period: MarketPeriod) => void;
  setView: (view: WealthMarketPriceView) => void;
  setTrend: (trend: MarketTrendSettings) => void;
  setTab: (tab: MarketDetailTab) => void;
  onOpen: (target: MarketInstrumentTarget) => void;
}) {
  const { accessToken, user } = useSession();
  const isEqual = target.kind === "equal-weight";
  const trendQuery = marketTrendQuery(target.trend);
  const history = useQuery({
    queryKey: ["market-monitor-series", user?.id, target.kind, target.symbol, target.period, trendQuery],
    queryFn: ({ signal }) => readMarketSeries(accessToken!, target.kind as MarketKind, target.symbol, target.period, signal, trendQuery),
    enabled: Boolean(accessToken) && !isEqual, staleTime: 60_000, retry: false,
  });
  const equal = useQuery({
    queryKey: ["market-monitor-equal", user?.id, trendQuery],
    queryFn: ({ signal }) => readMarketEqualWeight(accessToken!, signal, trendQuery),
    enabled: Boolean(accessToken) && isEqual,
    staleTime: 20_000,
    refetchInterval: (query) => query.state.data?.status === "loading" ? 2_000 : 300_000,
    retry: false,
  });
  const query = isEqual ? equal : history;
  const profile = useInstrumentMarketDetail(target, "profile", target.tab === "profile" || target.name === target.symbol);
  const name = profile.data?.fields?.find((field) => field.code === "name")?.value;
  const title = target.name === target.symbol && typeof name === "string" ? name : target.name;
  const bars = history.data?.rows ?? [];
  const points = equal.data?.rows ?? [];
  const latestBar = bars.at(-1);
  const last = isEqual ? points.at(-1) : latestBar;
  const change = last ? marketChange(last.close, last.previous_close) : null;
  const source = isEqual ? "WealthQuant · TuShare" : history.data?.source ?? profile.data?.source;
  const issue = query.isError || history.data?.status === "unavailable" || equal.data?.status === "incomplete";
  const unconfigured = query.data?.status === "unconfigured";
  const price = (value: number | null) => value !== null && target.kind === "fund"
    ? fundPrice.format(value) : formatMarketNumber(value);
  const subtitle = [
    target.kind === "equal-weight" ? "等权指数" : target.symbol,
    { index: "指数", stock: "A 股", fund: "场内基金", "equal-weight": null }[target.kind],
    source,
    target.kind === "stock" || target.kind === "fund" ? "未复权" : null,
  ].filter(Boolean).join(" · ");

  return (
    <>
      <div className="shrink-0 border-b border-border px-4 pb-3 pt-4 sm:px-6">
        {inline ? <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 className="text-xl font-semibold leading-tight">{title}</h2>
            <p className="mt-1 text-sm text-muted-foreground">{subtitle}</p>
          </div>
          {expand ? <Button variant="outline" size="sm" onClick={expand}><Maximize2 aria-hidden="true" /> 弹出详情</Button> : null}
        </div> : <>
          <DialogHeader className="pr-20 text-left">
            <DialogTitle className="text-xl">{title}</DialogTitle>
            <DialogDescription>{subtitle}</DialogDescription>
          </DialogHeader>
          <Button variant="ghost" size="icon" className="absolute right-11 top-2.5 size-8"
            onClick={minimize} aria-label="缩小到行情停靠栏">
            <Minus aria-hidden="true" />
          </Button>
        </>}
        <div className="mt-3 grid items-center gap-x-8 gap-y-3 md:grid-cols-[auto_1fr]">
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 tabular-nums">
            <strong className="text-2xl leading-none">{price(last?.close ?? null)}</strong>
            <span className={cn("font-semibold", marketTone(change))}>{formatMarketPercent(change)}</span>
            {last ? <span className="text-xs text-muted-foreground">{last.trade_date} 收盘</span> : null}
          </div>
          {latestBar ? <dl aria-label="最近交易日行情摘要" className="grid min-w-0 grid-cols-3 gap-x-4 gap-y-2 text-xs sm:grid-cols-5">
            {([
              ["昨收", price(latestBar.previous_close)], ["开盘", price(latestBar.open)],
              ["最高", price(latestBar.high)], ["最低", price(latestBar.low)],
              ["成交额", marketAmount(latestBar.amount)],
            ] as const).map(([label, value]) => (
              <div key={label} className="grid gap-0.5"><dt className="text-muted-foreground">{label}</dt>
                <dd className="font-medium tabular-nums">{value}</dd></div>
            ))}
          </dl> : null}
        </div>
      </div>
      <Tabs value={target.tab} onValueChange={(tab) => setTab(tab as MarketDetailTab)} activationMode="manual"
        className="flex min-h-0 flex-1 flex-col">
        <div className="shrink-0 px-4 sm:px-6">
          <MarketWorkspaceTabs label="标的详情" views={detailViews} />
        </div>
        <div key={inline ? undefined : target.tab}
          className={cn("min-w-0 px-4 py-4 sm:px-6", !inline && "min-h-0 flex-1 overflow-y-auto overscroll-contain")}>
          <TabsContent value="chart" className="mt-0 flex-col gap-3 data-[state=active]:flex">
            {!isEqual ? <div role="group" aria-label="图表区间" className="flex flex-wrap gap-1">
              {([30, 120, 365] as const).map((period) => (
                <Button key={period} variant={period === target.period ? "secondary" : "ghost"} size="sm"
                  aria-pressed={period === target.period} onClick={() => setPeriod(period)}>
                  {periodLabels[period]}
                </Button>
              ))}
            </div> : null}
            {query.isPending || (equal.data?.status === "loading" && !last) ? <LoadingState>正在读取日线…</LoadingState> : null}
            {last ? (
              <>
                {history.data?.status === "delayed" ? <p role="status" className="text-sm text-muted-foreground">显示最近一次成功读取的行情。</p> : null}
                {isEqual && equal.data?.pending_date ? <p role="status" className="text-sm text-muted-foreground">
                  {equal.data.status === "loading" ? "正在补齐" : "尚未核齐"} {equal.data.pending_date} 的股票行情与停牌记录。
                </p> : null}
                <MarketChart rows={isEqual ? points : bars} mode={isEqual ? "close" : target.view}
                  priceDecimals={target.kind === "fund" ? 3 : 2} volumeUnit={target.kind === "fund" ? "份" : "股"}
                  onModeChange={isEqual ? undefined : setView} trendSettings={target.trend} onTrendChange={setTrend} />
                <details className="text-sm">
                  <summary className="cursor-pointer font-medium">最近交易日明细</summary>
                  <Table>
                    <TableHeader><TableRow>
                      {(isEqual ? ["日期", "收盘点位", "涨跌幅", "有效样本", "全天停牌"] :
                        ["日期", "开盘", "最高", "最低", "收盘", target.kind === "fund" ? "成交量（份）" : "成交量（股）", "成交额"]).map((label) =>
                        <TableHead key={label} className="text-right first:text-left">{label}</TableHead>,
                      )}
                    </TableRow></TableHeader>
                    <TableBody>
                      {isEqual ? points.slice(-12).reverse().map((row) => (
                        <TableRow key={row.trade_date}>
                          {[row.trade_date, formatMarketNumber(row.close), formatMarketPercent(row.return_ratio), row.constituents, row.suspended].map((value, i) =>
                            <TableCell key={i} className="text-right tabular-nums first:text-left">{value}</TableCell>,
                          )}
                        </TableRow>
                      )) : bars.slice(-12).reverse().map((row) => (
                        <TableRow key={row.trade_date}>
                          {[row.trade_date, price(row.open), price(row.high), price(row.low),
                            price(row.close), row.volume?.toLocaleString("zh-CN") ?? "—", marketAmount(row.amount)].map((value, i) =>
                            <TableCell key={i} className="text-right tabular-nums first:text-left">{value}</TableCell>,
                          )}
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </details>
              </>
            ) : null}
            {!last && !query.isPending && equal.data?.status !== "loading" ? (
              <EmptyState title={unconfigured ? "TuShare 数据源尚未启用" : issue ? "日线暂不可用" : "所选区间暂无日线"}
                actionItems={unconfigured ? [{ href: "/data/sources", label: "查看数据源" }] : undefined} />
            ) : null}
            {issue && !unconfigured ? <Button variant="outline" className="w-fit" size="sm"
              disabled={query.isFetching} onClick={() => void query.refetch()}>重新读取</Button> : null}
          </TabsContent>
          <TabsContent value="profile" className="mt-0">
            <InstrumentProfilePanel target={target} profile={profile} quote={last} startDate={equal.data?.start_date} onOpen={onOpen} />
          </TabsContent>
          <TabsContent value="metrics" className="mt-0">
            <InstrumentMetricsPanel target={target} quote={last} analytics={query.data?.analytics} loading={query.isPending} />
          </TabsContent>
          <TabsContent value="factors" className="mt-0">
            <InstrumentFactorPanel target={target} quote={last} analytics={query.data?.analytics} loading={query.isPending} />
          </TabsContent>
        </div>
      </Tabs>
    </>
  );
}
