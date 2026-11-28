"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { ArrowLeft, ChartCandlestick, History } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { type FormEvent, type ReactNode, useEffect, useRef, useState } from "react";

import { marketWorkspaces } from "@/components/layout/main-navigation";
import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { DataTable } from "@/components/ui/data-table";
import { TableCell, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { DataPlatformErrorState } from "@/features/data-platform/data-platform-presenters";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import type { DataPlatformClient } from "@/lib/api/data-platform";
import { formatChinaDateTime, todayChinaIsoDate } from "@/lib/time";
import type { FixedDataVersionRead } from "@/types/data-platform";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { InlineInstrumentMarket } from "./instrument-market-dialog";
import { MarketIndexQuotes } from "./market-index-quotes";
import { MarketInstrumentSearch, MarketInstrumentSearchButton } from "./market-instrument-search";
import type { MarketInstrumentTarget } from "./instrument-market-panels";
import { MarketWorkspaceTabs, useMarketWorkspaceView } from "./market-workspace-layout";
import { defaultMarketTrend, marketTrendQuery, type MarketTrendSettings } from "./market-trend-settings";
import { useMarketChartHistory } from "./use-market-chart-history";
import { createMarketViewports, MarketChartPeriodControl, type MarketBarPeriod } from "./market-chart-period";
import type { MarketChartViewportRef } from "./wealth-market-chart-data";
import type { MarketChartHistoryControls } from "./wealth-market-chart";

const MarketStructurePanel = dynamic(
  () => import("./market-structure-panel").then((module) => module.MarketStructurePanel),
  { loading: () => <LoadingState>正在打开集合分析…</LoadingState> },
);
const PublicMarketPanel = dynamic(
  () => import("./public-market-panel").then((module) => module.PublicMarketPanel),
  { loading: () => <LoadingState>正在打开海外行情…</LoadingState> },
);
const MarketStockBoard = dynamic(
  () => import("./market-stock-board").then((module) => module.MarketStockBoard),
  { loading: () => <LoadingState>正在打开股票榜单…</LoadingState> },
);
const MarketStockGroups = dynamic(
  () => import("./market-stock-groups").then((module) => module.MarketStockGroups),
  { loading: () => <LoadingState>正在打开自选股组…</LoadingState> },
);
const MarketSavedFactors = dynamic(
  () => import("./market-saved-factors").then((module) => module.MarketSavedFactors),
  { loading: () => <LoadingState>正在打开因子数据…</LoadingState> },
);
const WealthMarketChart = dynamic(
  () => import("./wealth-market-chart").then((module) => module.WealthMarketChart),
  { ssr: false, loading: () => <LoadingState>正在打开图表…</LoadingState> },
);

const assetTypes = {
  stock: { key: "stock", label: "A 股", item: "cn_a_daily_bars", example: "600000.SH", unit: "元" },
  index: { key: "index", label: "中国指数", item: "cn_index_daily_bars", example: "000300.SH", unit: "点" },
  fund: { key: "fund", label: "ETF / 场内基金", item: "cn_fund_daily_bars", example: "510300.SH", unit: "元" },
} as const;

type AssetType = (typeof assetTypes)[keyof typeof assetTypes];
type MarketChartMode = "indices" | "instruments";
const marketAssetChoices = { indices: [assetTypes.index], instruments: [assetTypes.stock, assetTypes.fund] } as const;
const marketViews = {
  indices: [
    { value: "quotes", label: "指数行情" },
    { value: "structure", label: "集合分析" },
    { value: "global", label: "海外市场" },
  ],
  instruments: [
    { value: "quotes", label: "标的行情" },
    { value: "dashboard", label: "股票榜单" },
    { value: "groups", label: "自选股组" },
  ],
} as const;
const fixedView = { value: "versions", label: "固定版本" } as const;
const addressableViews = {
  indices: [...marketViews.indices, fixedView], instruments: [...marketViews.instruments, fixedView],
};
const viewAliases = { "market-structure": "structure", "market-benchmark-title": "quotes" };
type MarketRow = OpenApiSchemas["MarketChartRowRead"];

const prices = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const percentages = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });

function formatValue(value: number | null, percent = false) {
  return value === null ? "—" : (percent ? percentages : prices).format(value);
}

function addDays(value: string, days: number) {
  const date = new Date(`${value}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

export function MarketAnalysisWorkspace({ mode, initialSymbol, initialKind }: {
  mode: MarketChartMode; initialSymbol?: string; initialKind?: "stock" | "fund";
}) {
  const { client, isAuthenticated, cacheScope = "anonymous" } = useDataPlatformClient();
  const views = marketViews[mode];
  const choices = marketAssetChoices[mode];
  const [type, setType] = useState<AssetType["key"]>(() => initialKind ?? choices[0].key);
  const asset = choices.find((item) => item.key === type) ?? choices[0];
  const linkedSymbol = initialSymbol?.trim().toUpperCase() ?? "";
  const validLinkedSymbol = /^[A-Z0-9][A-Z0-9._-]{0,31}$/.test(linkedSymbol);
  const view = useMarketWorkspaceView(addressableViews[mode], viewAliases);
  const symbol = validLinkedSymbol && (mode === "indices" || asset.key === (initialKind ?? "stock"))
    ? linkedSymbol : asset.example;
  const [recent, setRecent] = useState<MarketInstrumentTarget[]>(() =>
    mode === "instruments" && /^\d{6}\.(SH|SZ|BJ)$/.test(linkedSymbol)
      ? [{ kind: initialKind ?? "stock", symbol: linkedSymbol, name: linkedSymbol }] : []);
  const [selectedSymbols, setSelectedSymbols] = useState<Partial<Record<AssetType["key"], string>>>({});
  const assetRecent = recent.filter((target) => target.kind === asset.key);
  const selected = assetRecent.find((target) => target.symbol === selectedSymbols[asset.key]) ?? assetRecent[0];
  const [visitedVersions, setVisitedVersions] = useState(false);
  const [returnView, setReturnView] = useState("quotes");
  const [visitedStructure, setVisitedStructure] = useState(false);
  const [visitedDashboard, setVisitedDashboard] = useState(false);
  const [visitedGroups, setVisitedGroups] = useState(false);
  const viewingVersions = view.value === "versions";
  const viewingStructure = view.value === "structure";
  const viewingDashboard = view.value === "dashboard";
  const viewingGroups = view.value === "groups";
  const fixedTitle = useRef<HTMLHeadingElement>(null);
  const fixedEntry = useRef<HTMLButtonElement>(null);
  const restoreFocus = useRef(false);

  useEffect(() => {
    if (!restoreFocus.current) return;
    restoreFocus.current = false;
    (viewingVersions ? fixedTitle.current : fixedEntry.current)?.focus();
  }, [viewingVersions]);

  function selectSymbol(target: MarketInstrumentTarget) {
    setRecent((items) => {
      const index = items.findIndex((item) => item.kind === target.kind && item.symbol === target.symbol);
      if (index < 0) return [target, ...items].slice(0, 12);
      const previous = items[index];
      const name = target.name === target.symbol ? previous.name : target.name;
      const listing_board = target.listing_board ?? previous.listing_board;
      if (previous.name === name && previous.listing_board === listing_board) return items;
      return items.map((item, i) => i === index ? { ...target, name, listing_board } : item);
    });
    setSelectedSymbols((symbols) => ({ ...symbols, [target.kind]: target.symbol }));
    updateInstrumentLocation(target.kind, target.symbol);
  }

  const assetPicker = choices.length > 1 ? <Select value={asset.key} onValueChange={(value) => {
    const next = value as AssetType["key"];
    setType(next);
    updateInstrumentLocation(next, selectedSymbols[next] ?? recent.find((item) => item.kind === next)?.symbol);
  }}>
    <SelectTrigger aria-label="标的类别" className="w-auto"><SelectValue /></SelectTrigger>
    <SelectContent><SelectGroup>
      {choices.map((item) => <SelectItem key={item.key} value={item.key}>{item.label}</SelectItem>)}
    </SelectGroup></SelectContent>
  </Select> : null;

  function selectView(value: string) {
    if (value === "versions") setReturnView(view.value);
    if (value === "versions" || viewingVersions) setVisitedVersions(true);
    if (value === "structure" || viewingStructure) setVisitedStructure(true);
    if (value === "dashboard" || viewingDashboard) setVisitedDashboard(true);
    if (value === "groups" || viewingGroups) setVisitedGroups(true);
    view.setValue(value);
  }

  function switchFixedView(value: string) {
    restoreFocus.current = true;
    selectView(value);
  }

  return (
    <PageStack className="gap-4">
      <PageHeader title={marketWorkspaces[mode].label}
        actions={isAuthenticated ? <>
          {viewingVersions ? <>
            <Button variant="outline" size="sm" onClick={() => switchFixedView(returnView)}><ArrowLeft aria-hidden="true" />返回行情</Button>
            <Button asChild variant="outline" size="sm"><Link href={`/data/assets?item=${asset.item}`}>标准数据</Link></Button>
          </> : <Button ref={fixedEntry} variant="outline" size="sm" onClick={() => switchFixedView("versions")}><History aria-hidden="true" />固定版本</Button>}
          <MarketInstrumentSearchButton initialScope={mode === "indices" ? "index" : "all"} />
        </> : undefined}
      />
      {isAuthenticated && client ? (
        <Tabs value={view.value} onValueChange={selectView}
          activationMode="manual" className="min-w-0 max-sm:[&>[role=tablist]>[role=tab]]:basis-auto xl:[&_.scroll-mt-24]:scroll-mt-28">
          {!viewingVersions ? <MarketWorkspaceTabs label={`${marketWorkspaces[mode].label}视图`} views={views} pageNavigation /> : null}
          {mode === "instruments" ? <TabsContent value="dashboard" forceMount className="mt-4 data-[state=inactive]:hidden">
            {viewingDashboard || visitedDashboard ? <MarketStockBoard key={cacheScope} active={viewingDashboard} /> : null}
          </TabsContent> : null}
          {mode === "instruments" ? <TabsContent value="groups" forceMount className="mt-4 data-[state=inactive]:hidden">
            {viewingGroups || visitedGroups ? <MarketStockGroups key={cacheScope} active={viewingGroups} /> : null}
          </TabsContent> : null}
          <TabsContent value="quotes" forceMount={mode === "indices" ? true : undefined} className="mt-4 data-[state=inactive]:hidden">
            {mode === "indices" ? <MarketIndexQuotes symbol={validLinkedSymbol ? linkedSymbol : ""} active={view.value === "quotes"} /> :
              <div className="grid min-w-0 gap-4">
                <Card className="min-w-0 shadow-none">
                  <MarketLiveLookup key={asset.key} asset={asset} symbol={selected?.symbol ?? ""} onOpen={selectSymbol}
                    assetPicker={assetPicker} />
                </Card>
                {selected ? <div className={`grid min-w-0 items-start gap-3 ${assetRecent.length > 1 ? "xl:grid-cols-[10rem_minmax(0,1fr)]" : ""}`}>
                  {assetRecent.length > 1 ? <RecentInstruments items={assetRecent} selected={selected.symbol} onSelect={selectSymbol} /> : null}
                  <Card className="min-w-0 shadow-none"><InlineInstrumentMarket key={`${asset.key}:${selected.symbol}`} target={selected} /></Card>
                </div> : <EmptyState title={`查看${asset.label}日线`}
                  action={<Button variant="outline" size="sm"
                    onClick={() => selectSymbol({ kind: asset.key, name: asset.example, symbol: asset.example })}>查看 {asset.example}</Button>}>
                  可用名称或代码搜索，查看行情、资料、指标和因子。
                </EmptyState>}
              </div>}
          </TabsContent>
          {mode === "indices" ? <TabsContent value="structure" forceMount className="mt-4 data-[state=inactive]:hidden">
            {viewingStructure || visitedStructure ? <MarketStructurePanel active={viewingStructure} /> : null}
          </TabsContent> : null}
          {mode === "indices" ? <TabsContent value="global" className="mt-4">
            <PublicMarketPanel overseasOnly />
          </TabsContent> : null}
          <TabsContent value="versions" forceMount aria-labelledby="market-fixed-versions-title"
            className="min-w-0 gap-4 data-[state=active]:grid data-[state=inactive]:hidden">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b pb-3">
              <h2 id="market-fixed-versions-title" ref={fixedTitle} tabIndex={-1} className="text-base font-semibold">固定版本行情</h2>
              {assetPicker}
            </div>
            {viewingVersions || visitedVersions ? <MarketSelection key={`${cacheScope}:${asset.item}`} asset={asset}
              symbol={selected?.symbol ?? symbol} client={client} cacheScope={cacheScope} active={viewingVersions} /> : null}
          </TabsContent>
        </Tabs>
      ) : <LoginRequiredState>登录后查看行情和已授权的固定版本。</LoginRequiredState>}
    </PageStack>
  );
}

function updateInstrumentLocation(kind: MarketInstrumentTarget["kind"], symbol?: string) {
  const url = new URL(window.location.href);
  if (kind === "fund") url.searchParams.set("kind", kind);
  else url.searchParams.delete("kind");
  if (symbol) url.searchParams.set("symbol", symbol);
  else url.searchParams.delete("symbol");
  window.history.replaceState(null, "", url);
}

function RecentInstruments({ items, selected, onSelect }: {
  items: MarketInstrumentTarget[]; selected: string; onSelect: (target: MarketInstrumentTarget) => void;
}) {
  return <Card className="min-w-0 shadow-none xl:sticky xl:top-28">
    <CardHeader className="border-b px-3 py-2.5">
      <CardTitle asChild className="text-sm"><h2 id="market-recent-title">最近查看</h2></CardTitle>
    </CardHeader>
    <nav aria-labelledby="market-recent-title" className="min-w-0 p-1.5">
      <ul className="flex gap-1 overflow-auto xl:max-h-[60dvh] xl:flex-col">
        {items.map((target) => <li key={target.symbol} className="shrink-0">
          <Button variant={target.symbol === selected ? "secondary" : "ghost"} size="sm"
            className="h-auto min-h-9 w-full justify-start py-1.5 text-left tabular-nums" aria-current={target.symbol === selected ? "true" : undefined}
            onClick={() => onSelect(target)}>
            <ChartCandlestick aria-hidden="true" className="text-muted-foreground" />
            <span className="grid min-w-0 gap-0.5">
              <span className="truncate" title={target.name}>{target.name}</span>
              {target.name !== target.symbol ? <span className="text-xs text-muted-foreground">{target.symbol}</span> : null}
            </span>
          </Button>
        </li>)}
      </ul>
    </nav>
  </Card>;
}

function MarketLiveLookup({ asset, symbol, onOpen, assetPicker }: {
  asset: AssetType;
  symbol: string;
  onOpen: (target: MarketInstrumentTarget) => void;
  assetPicker: ReactNode;
}) {
  return <div className="grid items-start gap-2 p-4 sm:grid-cols-[auto_minmax(16rem,29rem)] sm:justify-start">
    {assetPicker}
    <MarketInstrumentSearch scope={asset.key} label="搜索行情标的" initialValue={symbol} onSelect={onOpen} stockGroupActions />
  </div>;
}

function MarketSelection({ asset, symbol, client, cacheScope, active }: {
  asset: AssetType;
  symbol: string;
  client: DataPlatformClient;
  cacheScope: string;
  active: boolean;
}) {
  const [selection, setSelection] = useState<{ item: string; id: string }>();
  const versions = useInfiniteQuery({
    queryKey: ["market-chart-versions", cacheScope, asset.item],
    queryFn: ({ pageParam, signal }) => client.listFixedDataVersions(asset.item, pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.next_cursor,
    enabled: active,
    retry: false,
  });
  const items = versions.data?.pages.flatMap((page) => page.items) ?? [];
  const selected = items.find(({ id }) => selection?.item === asset.item && selection.id === id);
  const ref = selected ?? (items.length === 1 && !versions.hasNextPage ? items[0] : undefined);
  const detail = useQuery({
    queryKey: ["market-chart-version", cacheScope, ref?.id],
    queryFn: ({ signal }) => client.getFixedDataVersion(ref!.id, signal),
    enabled: active && Boolean(ref),
    retry: false,
  });

  const versionPicker = <Field>
    <FieldLabel htmlFor="market-version">固定行情版本</FieldLabel>
    <div className="flex flex-wrap items-center gap-2">
      <Select value={ref?.id ?? ""} onValueChange={(id) => setSelection({ item: asset.item, id })} disabled={!items.length}>
        <SelectTrigger className="w-full sm:max-w-lg" id="market-version"><SelectValue placeholder="选择固定版本" /></SelectTrigger>
        <SelectContent><SelectGroup>
          {items.map((item) => (
            <SelectItem key={item.id} value={item.id}>{item.label} · {formatChinaDateTime(item.registered_at)}</SelectItem>
          ))}
        </SelectGroup></SelectContent>
      </Select>
      {versions.hasNextPage ? (
        <Button type="button" variant="ghost" size="sm"
          disabled={versions.isFetchingNextPage} onClick={() => void versions.fetchNextPage()}>
          {versions.isFetchingNextPage ? "正在加载…" : "加载更多版本"}
        </Button>
      ) : null}
    </div>
  </Field>;

  return (
    <>
      {!detail.data ? <Card className="shadow-none"><CardContent className="p-4 sm:p-4">{versionPicker}</CardContent></Card> : null}
      {versions.isPending ? <LoadingState>正在读取固定行情版本…</LoadingState> : null}
      {versions.isError ? <DataPlatformErrorState error={versions.error} onRetry={() => void versions.refetch()} /> : null}
      {versions.isSuccess && !items.length ? (
        <EmptyState title={`暂无可读的${asset.label}日行情版本`}
          actionItems={[{ href: `/data/assets?item=${asset.item}`, label: "查看标准数据" }]}>
          行情与指标来自已授权的固定数据版本。
        </EmptyState>
      ) : null}
      {items.length > 0 && !ref ? <EmptyState title="选择固定版本后查看行情" /> : null}
      {ref && detail.isPending ? <LoadingState>正在读取版本覆盖范围…</LoadingState> : null}
      {detail.isError ? <DataPlatformErrorState error={detail.error} onRetry={() => void detail.refetch()} /> : null}
      {detail.data ? (
        <MarketVersionWorkspace key={`${detail.data.reference.id}:${symbol}`} asset={asset} symbol={symbol}
          detail={detail.data} client={client} cacheScope={cacheScope} active={active} versionPicker={versionPicker} />
      ) : null}
    </>
  );
}

function MarketVersionWorkspace({ asset, symbol: initialSymbol, detail, client, cacheScope, active, versionPicker }: {
  asset: AssetType;
  symbol: string;
  detail: FixedDataVersionRead;
  client: DataPlatformClient;
  cacheScope: string;
  active: boolean;
  versionPicker: ReactNode;
}) {
  const [draft, setDraft] = useState(initialSymbol);
  const [applied, setApplied] = useState(initialSymbol);
  const [trend, setTrend] = useState(defaultMarketTrend);
  const [period, setPeriod] = useState<MarketBarPeriod>("day");
  const [viewports] = useState(() => createMarketViewports());
  const trendQuery = marketTrendQuery(trend);
  const symbol = draft.trim().toUpperCase();
  const validSymbol = /^[A-Z0-9][A-Z0-9._-]{0,31}$/.test(symbol);
  const versionStart = detail.business_time_start?.slice(0, 10);
  const versionEnd = detail.business_time_end?.slice(0, 10) ?? addDays(todayChinaIsoDate(), 1);
  const series = useMarketChartHistory({
    queryKey: ["market-fixed-history", cacheScope, detail.reference.id, applied, versionStart, versionEnd, trendQuery, period],
    async fetchPage(before, signal) {
      const end = before ?? versionEnd;
      if (period !== "day") {
        return client.getMarketChartHistory(detail.reference.id, { symbol: applied, before: end, period }, signal, trendQuery);
      }
      const windowStart = addDays(end, -184);
      const start = versionStart && versionStart > windowStart ? versionStart : windowStart;
      const response = await client.getMarketChart(detail.reference.id, { symbol: applied, start, end }, signal, trendQuery);
      const hasMore = versionStart ? start > versionStart : response.rows.length > 0;
      return { ...response, next_before: hasMore ? start : null };
    },
    enabled: active && Boolean(applied) && (!versionStart || versionStart < versionEnd),
    prefetch: active,
    staleTime: Infinity,
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!validSymbol) return;
    if (applied === symbol) void series.refetch();
    else setApplied(symbol);
  }

  return (
    <>
      <Card className="shadow-none">
        <CardContent className="grid gap-4 p-4 sm:p-4">
          {versionPicker}
          {detail.business_time_start || detail.business_time_end ? <p className="text-sm tabular-nums text-muted-foreground">
            版本覆盖 {detail.business_time_start?.slice(0, 10) ?? "—"} 至 {detail.business_time_end?.slice(0, 10) ?? "—"}
          </p> : null}
          <form onSubmit={submit} className="flex flex-wrap items-end gap-3 border-t pt-4">
            <FieldGroup className="w-full sm:w-auto">
              <Field className="gap-1.5">
                <FieldLabel htmlFor="market-symbol" className="sr-only">标的代码</FieldLabel>
                <Input required id="market-symbol" aria-describedby="market-symbol-hint" autoComplete="off"
                  maxLength={32} value={draft} placeholder={asset.example} onChange={(event) => setDraft(event.target.value)} />
                <FieldDescription id="market-symbol-hint" className="sr-only">使用固定版本中的完整标的代码。</FieldDescription>
              </Field>
            </FieldGroup>
            <Button type="submit" disabled={!validSymbol || series.isFetching}>查看标的</Button>
          </form>
        </CardContent>
      </Card>
      <MarketChartPeriodControl value={period} onChange={setPeriod} />
      {series.isFetching && !series.data ? <LoadingState>正在读取固定行情…</LoadingState> : null}
      {series.isError && !series.head ? <DataPlatformErrorState error={series.error} onRetry={() => void series.refetch()} /> : null}
      {series.head ? (
        <MarketObservations
          key={applied} data={series.head} rows={series.rows} asset={asset} client={client} cacheScope={cacheScope}
          trend={trend} setTrend={setTrend} history={series.controls} period={period} viewport={viewports[period]}
        />
      ) : null}
    </>
  );
}

function MarketObservations({ data, rows, asset, client, cacheScope, trend, setTrend, history, period, viewport }: {
  data: OpenApiSchemas["MarketChartRead"];
  asset: AssetType;
  rows: MarketRow[];
  client: DataPlatformClient;
  cacheScope: string;
  trend: MarketTrendSettings;
  setTrend: (trend: MarketTrendSettings) => void;
  history: MarketChartHistoryControls;
  period: MarketBarPeriod;
  viewport: MarketChartViewportRef;
}) {
  const last = rows.at(-1);

  return (
    <Card>
      <CardHeader>
        <CardTitle asChild><h2>{data.symbol}</h2></CardTitle>
        <CardDescription>
          {data.reference.label} · {asset.key === "index" ? "指数点位" : "未复权价格"}（{asset.unit}）
          {last ? ` · ${last.trade_date} 收盘 ${formatValue(last.close)}` : ""}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <Tabs defaultValue="price">
          <TabsList aria-label="行情视图">
            <TabsTrigger value="price">K 线</TabsTrigger>
            <TabsTrigger value="indicators">技术指标</TabsTrigger>
            <TabsTrigger value="factors">因子</TabsTrigger>
          </TabsList>
          <TabsContent value="price">
            {rows.length ? (
              <>
                <WealthMarketChart key={period} rows={rows} mode="price" period={period} priceDecimals={asset.key === "fund" ? 3 : 2}
                  trendSettings={trend} onTrendChange={setTrend} history={history} viewport={viewport} />
                <ObservationsTable rows={rows} mode="price" />
              </>
            ) : <EmptyState title="已读取区间暂无行情">
              {history.hasMore ? <Button size="sm" variant="outline" onClick={history.loadOlder} disabled={history.pending}>
                {history.pending ? "正在加载历史行情…" : history.failed ? "重试加载历史" : "查找更早行情"}
              </Button> : "可核对标的代码和固定版本。"}
            </EmptyState>}
          </TabsContent>
          <TabsContent value="indicators" className="gap-3 data-[state=active]:grid">
            <div>
              <h3 className="font-medium">RSI20</h3>
              <p className="text-sm text-muted-foreground">MA 与 RSI 使用所选周期的有效收盘价，样本不足时留空。</p>
            </div>
            {rows.some((row) => row.rsi_20 !== null) ? (
              <WealthMarketChart key={period} rows={rows} mode="rsi" period={period} history={history} viewport={viewport} />
            ) : <EmptyState title="样本不足以显示 RSI20">完整窗口至少需要 21 个收盘价。</EmptyState>}
            {rows.length ? <ObservationsTable rows={rows} mode="indicators" /> : null}
          </TabsContent>
          <TabsContent value="factors" className="gap-5 data-[state=active]:grid">
            <div>
              <h3 className="font-medium">五期价格动量</h3>
              <p className="mb-3 text-sm text-muted-foreground">衡量同一行情版本内跨五期的收盘价变化。</p>
              {rows.some((row) => row.price_momentum_5 !== null) ? (
                <WealthMarketChart key={period} rows={rows} mode="momentum" period={period} history={history} viewport={viewport} />
              ) : <EmptyState title="样本不足以显示五期动量">完整窗口至少需要 6 个收盘价。</EmptyState>}
              {rows.length ? <ObservationsTable rows={rows} mode="momentum" /> : null}
            </div>
            {asset.key === "stock" ? <MarketSavedFactors client={client} cacheScope={cacheScope} symbol={data.symbol} /> : null}
          </TabsContent>
        </Tabs>
      </CardContent>
    </Card>
  );
}

function ObservationsTable({ rows, mode }: { rows: MarketRow[]; mode: "price" | "indicators" | "momentum" }) {
  const fields = mode === "price"
    ? ([["open", "开盘"], ["high", "最高"], ["low", "最低"], ["close", "收盘"], ["volume", "成交量"], ["amount", "成交额"]] as const)
    : mode === "indicators" ? ([["sma_5", "MA5"], ["sma_20", "MA20"], ["rsi_20", "RSI20"]] as const)
    : ([["price_momentum_5", "五期价格动量"]] as const);

  return (
    <details className="min-w-0 text-sm">
      <summary className="cursor-pointer py-2 font-medium">查看数值明细</summary>
      <DataTable<MarketRow> aria-label="按日观测值" rows={rows} pageSize={15} resetKey={mode}
        initialSort={{ column: 0, direction: "descending" }} columns={[
          { label: "日期", value: row => row.trade_date, className: "sticky left-0 z-[1] bg-muted" },
          ...fields.map(([field, label]) => ({ label, value: (row: MarketRow) => row[field], className: "text-right" })),
        ]}>
        {shown => shown.map(row => <TableRow key={row.trade_date}>
          <TableCell className="sticky left-0 z-[1] bg-card">{row.trade_date}</TableCell>
          {fields.map(([field]) => <TableCell key={field} className="text-right tabular-nums">{formatValue(row[field], mode === "momentum")}</TableCell>)}
        </TableRow>)}
      </DataTable>
    </details>
  );
}
