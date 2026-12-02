"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { ArrowLeft, History } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, type ReactNode, useEffect, useRef, useState } from "react";

import { marketIndexSections, marketWorkspaces } from "@/components/layout/main-navigation";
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

import { MarketBoardHeader, MarketBoardsPage, MarketWorkspaceFrame } from "./market-board-layout";
import { MarketIndexQuotes } from "./market-index-quotes";
import { MarketInstrumentSearchButton } from "./market-instrument-search";
import type { MarketInstrumentTarget } from "./instrument-market-panels";
import { MarketWorkspaceTabs, openMarketViewInCurrentPage, useMarketWorkspaceView } from "./market-workspace-layout";
import { defaultMarketTrend, marketTrendQuery, type MarketTrendSettings } from "./market-trend-settings";
import { FixedMarketMetricChart, MarketPriceChart } from "./market-price-chart";
import { useMarketChartHistory } from "./use-market-chart-history";
import { MarketSecurityWorkspace } from "./market-security-workspace";
import { MarketChartPeriodControl, type MarketBarPeriod } from "./market-chart-period";
import { isBeijingExchangeIndex, isBeijingStock } from "./stock-listing";
import type { MarketChartHistoryControls } from "./wealth-market-chart";

const MarketStructurePanel = dynamic(
  () => import("./market-structure-panel").then((module) => module.MarketStructurePanel),
  { loading: () => <LoadingState>正在打开板块数据…</LoadingState> },
);
const GlobalMacroWorkspace = dynamic(
  () => import("./global-macro-workspace").then((module) => module.GlobalMacroWorkspace),
  { loading: () => <LoadingState>正在打开全球市场…</LoadingState> },
);
const MarketStockBoard = dynamic(
  () => import("./market-stock-board").then((module) => module.MarketStockBoard),
  { loading: () => <LoadingState>正在打开股票榜单…</LoadingState> },
);
const MarketStockGroups = dynamic(
  () => import("./market-stock-groups").then((module) => module.MarketStockGroups),
  { loading: () => <LoadingState>正在打开股票分组…</LoadingState> },
);
const MarketSavedFactors = dynamic(
  () => import("./market-saved-factors").then((module) => module.MarketSavedFactors),
  { loading: () => <LoadingState>正在打开因子数据…</LoadingState> },
);
const assetTypes = {
  stock: { key: "stock", label: "股票", item: "cn_a_daily_bars", example: "600000.SH", unit: "元" },
  index: { key: "index", label: "中国指数", item: "cn_index_daily_bars", example: "000300.SH", unit: "点" },
  fund: { key: "fund", label: "ETF / 场内基金", item: "cn_fund_daily_bars", example: "510300.SH", unit: "元" },
} as const;

type AssetType = (typeof assetTypes)[keyof typeof assetTypes];
type MarketChartMode = "indices" | "instruments";
type IndexSection = Exclude<keyof typeof addressableViews, MarketChartMode>;
const securityAssetTypes = [assetTypes.stock, assetTypes.fund] as const;
const marketViews = [
  { value: "quotes", label: "A 股指数" },
  { value: "styles", label: "风格比较" },
  { value: "global", label: "全球市场" },
] as const;
const instrumentViews = [
  { value: "stock", label: assetTypes.stock.label },
  { value: "fund", label: assetTypes.fund.label },
  { value: "dashboard", label: "股票榜单" },
] as const;
const fixedView = { value: "versions", label: "固定版本" } as const;
const addressableViews = {
  indices: [...marketViews, fixedView],
  instruments: [...instrumentViews, fixedView],
  industries: [{ value: "industries", label: marketIndexSections.industries.label }, fixedView],
  themes: [{ value: "themes", label: marketIndexSections.themes.label }, fixedView],
  groups: [{ value: "groups", label: marketIndexSections.groups.label }, fixedView],
};
const indexViewAliases = { "market-benchmark-title": "quotes" };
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

export function MarketAnalysisWorkspace({ mode, indexSection, initialSymbol, initialKind = "stock", initialQuery }: {
  mode: MarketChartMode; indexSection?: IndexSection; initialSymbol?: string; initialKind?: "stock" | "fund"; initialQuery?: string;
}) {
  const { client, isAuthenticated, cacheScope = "anonymous" } = useDataPlatformClient();
  const router = useRouter();
  const title = indexSection ? marketIndexSections[indexSection].label : marketWorkspaces[mode].label;
  const [fixedKind, setFixedKind] = useState(initialKind);
  const [lookup, setLookup] = useState(initialQuery);
  const linkedSymbol = initialSymbol?.trim().toUpperCase() ?? "";
  const unsupportedLinkedStock = mode === "instruments" && initialKind === "stock" && isBeijingStock(linkedSymbol);
  const validLinkedSymbol = /^[A-Z0-9][A-Z0-9._-]{0,31}$/.test(linkedSymbol)
    && !unsupportedLinkedStock && !(mode === "indices" && isBeijingExchangeIndex(linkedSymbol));
  const defaultView = indexSection ?? (mode === "instruments" ? initialKind : "quotes");
  const view = useMarketWorkspaceView(addressableViews[indexSection ?? mode],
    mode === "indices" ? indexViewAliases : undefined, defaultView);
  const viewingVersions = view.value === "versions";
  const asset = mode === "indices" ? assetTypes.index
    : assetTypes[viewingVersions ? fixedKind : view.value === "fund" ? "fund" : "stock"];
  const legacyStructure = mode === "indices" && !indexSection && (view.anchor === "structure" || view.anchor === "market-structure");
  const legacyGroups = !indexSection && view.anchor === "groups";
  useEffect(() => {
    if (legacyStructure) router.replace(`${marketIndexSections.industries.href}${window.location.search}`);
    if (legacyGroups) {
      const params = new URLSearchParams(window.location.search);
      const linked = new URLSearchParams();
      for (const key of ["group", "member"]) {
        const value = params.get(key);
        if (value) linked.set(key, value);
      }
      router.replace(`${marketIndexSections.groups.href}${linked.size ? `?${linked}` : ""}`);
    }
  }, [legacyGroups, legacyStructure, router]);
  const symbol = validLinkedSymbol && (mode === "indices" || asset.key === initialKind)
    ? linkedSymbol : asset.example;
  const [recent, setRecent] = useState<MarketInstrumentTarget[]>(() =>
    mode === "instruments" && validLinkedSymbol && /^\d{6}\.(SH|SZ)$/.test(linkedSymbol)
      ? [{ kind: initialKind, symbol: linkedSymbol, name: linkedSymbol }] : []);
  const [selectedSymbols, setSelectedSymbols] = useState<Partial<Record<AssetType["key"], string>>>({});
  const assetRecent = recent.filter((target) => target.kind === asset.key);
  const selected = assetRecent.find((target) => target.symbol === selectedSymbols[asset.key]) ?? assetRecent[0];
  const [visitedVersions, setVisitedVersions] = useState(false);
  const [returnView, setReturnView] = useState<string>(defaultView);
  const [visitedDashboard, setVisitedDashboard] = useState(false);
  const [visitedStyles, setVisitedStyles] = useState(false);
  const viewingDashboard = view.value === "dashboard";
  const viewingStyles = view.value === "styles";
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
    setLookup(undefined);
    const url = instrumentLocation(target.kind, target.symbol);
    url.searchParams.delete("q");
    window.history.replaceState(null, "", url);
  }

  const selectedSymbolFor = (kind: AssetType["key"]) => selectedSymbols[kind]
    ?? recent.find((item) => item.kind === kind)?.symbol;
  const fixedAssetPicker = mode === "instruments" ? <Select value={fixedKind} onValueChange={(value) => {
    if (value !== "stock" && value !== "fund") return;
    setFixedKind(value);
    window.history.replaceState(null, "", instrumentLocation(value, selectedSymbolFor(value)));
  }}>
    <SelectTrigger aria-label="标的类别" className="w-auto"><SelectValue /></SelectTrigger>
    <SelectContent><SelectGroup>
      {securityAssetTypes.map((item) => <SelectItem key={item.key} value={item.key}>{item.label}</SelectItem>)}
    </SelectGroup></SelectContent>
  </Select> : null;

  function selectView(value: string) {
    if (value === "versions") {
      setReturnView(view.value);
      if (asset.key !== "index") setFixedKind(asset.key);
    }
    if (value === "versions" || viewingVersions) setVisitedVersions(true);
    if (value === "dashboard" || viewingDashboard) setVisitedDashboard(true);
    if (value === "styles" || viewingStyles) setVisitedStyles(true);
    if (indexSection && value === indexSection) {
      openMarketViewInCurrentPage(`${marketIndexSections[indexSection].href}${window.location.search}`);
      return;
    }
    if (mode === "instruments" && (value === "stock" || value === "fund")) {
      const url = instrumentLocation(value, selectedSymbolFor(value));
      url.hash = value;
      openMarketViewInCurrentPage(url.href);
      return;
    }
    view.setValue(value);
  }

  function navigateIndex(href: string) {
    const targetUrl = new URL(href, window.location.href);
    if (targetUrl.pathname !== window.location.pathname) return false;
    targetUrl.search = window.location.search;
    return openMarketViewInCurrentPage(targetUrl.href);
  }

  function switchFixedView(value: string) {
    restoreFocus.current = true;
    selectView(value);
  }

  const pageActions = isAuthenticated ? <>
          {viewingVersions ? <>
            <Button variant="outline" size="sm" onClick={() => switchFixedView(returnView)}><ArrowLeft aria-hidden="true" />返回行情</Button>
            <Button asChild variant="outline" size="sm"><Link href={`/data/assets?item=${asset.item}`}>标准数据</Link></Button>
          </> : <Button ref={fixedEntry} variant="outline" size="sm"
            onClick={() => switchFixedView("versions")}><History aria-hidden="true" />固定版本</Button>}
          <MarketInstrumentSearchButton key={asset.key} initialScope={asset.key} />
        </> : undefined;
  const canView = isAuthenticated && Boolean(client);
  const content = isAuthenticated && client ? <>
          {!viewingVersions && mode === "indices" && !indexSection && !legacyStructure && !legacyGroups
            ? <MarketWorkspaceTabs label="市场视图" views={marketViews} level={2} /> : null}
          {mode === "instruments" ? <TabsContent value="dashboard" forceMount className="mt-0 data-[state=inactive]:hidden">
            {viewingDashboard || visitedDashboard ? <MarketStockBoard key={cacheScope} active={viewingDashboard} /> : null}
          </TabsContent> : null}
          {indexSection === "groups" ? <div hidden={viewingVersions}>
            <MarketStockGroups key={cacheScope} active={!viewingVersions} />
          </div> : null}
          {mode === "indices" && !indexSection && !legacyStructure && !legacyGroups ? <TabsContent value="quotes" forceMount
            className="mt-4 data-[state=inactive]:hidden">
            <MarketIndexQuotes symbol={validLinkedSymbol ? linkedSymbol : ""} active={view.value === "quotes"} />
          </TabsContent> : null}
          {mode === "instruments" && asset.key !== "index" ? <TabsContent key={asset.key} value={asset.key} className="mt-0">
            <MarketSecurityWorkspace kind={asset.key} example={asset.example} recent={assetRecent} selected={selected}
              lookup={lookup} unsupportedSymbol={asset.key === "stock" && unsupportedLinkedStock ? linkedSymbol : undefined} onSelect={selectSymbol} />
          </TabsContent> : null}
          {(indexSection === "industries" || indexSection === "themes") && !viewingVersions
            ? <MarketStructurePanel section={indexSection} /> : null}
          {mode === "indices" && !indexSection && (viewingStyles || visitedStyles)
            ? <TabsContent value="styles" forceMount className="mt-4 data-[state=inactive]:hidden">
              <MarketStructurePanel section="styles" active={viewingStyles} />
            </TabsContent> : null}
          {mode === "indices" && !indexSection ? <TabsContent value="global" className="mt-4">
            <GlobalMacroWorkspace />
          </TabsContent> : null}
          <TabsContent value="versions" forceMount aria-labelledby="market-fixed-versions-title"
            className="min-w-0 gap-4 data-[state=active]:grid data-[state=inactive]:hidden">
            <Card><MarketBoardHeader title="固定版本行情" id="market-fixed-versions-title" headingRef={fixedTitle} actions={fixedAssetPicker} /></Card>
            {viewingVersions || visitedVersions ? <MarketSelection key={`${cacheScope}:${asset.item}`} asset={asset}
              symbol={selected?.symbol ?? symbol} client={client} cacheScope={cacheScope} active={viewingVersions} /> : null}
          </TabsContent>
      </> : <LoginRequiredState>登录后查看行情和已授权的固定版本。</LoginRequiredState>;

  const tabsProps = { value: view.value, onValueChange: selectView, activationMode: "manual" as const,
    className: "min-w-0 xl:[&_.scroll-mt-24]:scroll-mt-28" };
  return mode === "indices"
    ? <MarketBoardsPage section={indexSection} actions={pageActions} onNavigate={navigateIndex}
      showSections={canView && !viewingVersions}><Tabs {...tabsProps}>{content}</Tabs></MarketBoardsPage>
    : <Tabs {...tabsProps}>
      <MarketWorkspaceFrame title={title} description="沪深 A 股、ETF 与场内基金行情" actions={pageActions}
        navigation={canView && !viewingVersions ? <MarketWorkspaceTabs label={`${title}视图`} views={instrumentViews} /> : undefined}>
        {content}
      </MarketWorkspaceFrame>
    </Tabs>;
}

function instrumentLocation(kind: MarketInstrumentTarget["kind"], symbol?: string) {
  const url = new URL(window.location.href);
  if (kind === "fund") url.searchParams.set("kind", kind);
  else url.searchParams.delete("kind");
  if (symbol) url.searchParams.set("symbol", symbol);
  else url.searchParams.delete("symbol");
  return url;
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
      {!detail.data ? <Card variant="flat"><CardContent className="p-4 sm:p-4">{versionPicker}</CardContent></Card> : null}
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
  const trendQuery = marketTrendQuery(trend);
  const symbol = draft.trim().toUpperCase();
  const validSymbol = /^[A-Z0-9][A-Z0-9._-]{0,31}$/.test(symbol);
  const versionStart = detail.business_time_start?.slice(0, 10);
  const versionEnd = detail.business_time_end?.slice(0, 10) ?? addDays(todayChinaIsoDate(), 1);
  const series = useMarketChartHistory({
    queryKey: ["market-fixed-history", cacheScope, detail.reference.id, applied, versionStart, versionEnd, trendQuery, period],
    fetchPage: (before, signal) => client.getMarketChartHistory(
      detail.reference.id, { symbol: applied, before: before ?? versionEnd, period }, signal, trendQuery,
    ),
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
      <Card variant="flat">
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
          trend={trend} setTrend={setTrend} history={series.controls} period={period}
        />
      ) : null}
    </>
  );
}

function MarketObservations({ data, rows, asset, client, cacheScope, trend, setTrend, history, period }: {
  data: OpenApiSchemas["MarketChartRead"];
  asset: AssetType;
  rows: MarketRow[];
  client: DataPlatformClient;
  cacheScope: string;
  trend: MarketTrendSettings;
  setTrend: (trend: MarketTrendSettings) => void;
  history: MarketChartHistoryControls;
  period: MarketBarPeriod;
}) {
  const last = rows.at(-1);
  const source = { mode: "version", id: `${data.reference.id}:${data.symbol}:${period}`, name: `${data.symbol} · ${data.reference.label}`,
    priceUnit: asset.key === "index" ? "index" : "price" } as const;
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
                <MarketPriceChart rows={rows} mode="price" period={period} priceDecimals={asset.key === "fund" ? 3 : 2}
                  trendSettings={trend} onTrendChange={setTrend} history={history}
                  source={source} />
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
            <FixedMarketMetricChart source={source} rows={rows} metricKey="rsi" history={history} />
            {rows.length ? <ObservationsTable rows={rows} mode="indicators" /> : null}
          </TabsContent>
          <TabsContent value="factors" className="gap-5 data-[state=active]:grid">
            <div>
              <h3 className="font-medium">五期价格动量</h3>
              <p className="mb-3 text-sm text-muted-foreground">衡量同一行情版本内跨五期的收盘价变化。</p>
              <FixedMarketMetricChart source={source} rows={rows} metricKey="momentum5" history={history} />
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
