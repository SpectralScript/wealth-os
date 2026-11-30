"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Pencil, Plus, Trash2 } from "lucide-react";
import dynamic from "next/dynamic";
import { useId, useRef, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { WorkspaceSplit } from "@/components/layout/page-layout";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { DataTable } from "@/components/ui/data-table";
import { TableCell, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useSession } from "@/features/auth/session-context";
import { DataPlatformErrorState } from "@/features/data-platform/data-platform-presenters";
import { deleteWatchlist, readWatchlistMarket, watchlistStockSymbol, type StockWatchlist } from "@/lib/api/watchlists";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { InlineInstrumentMarket } from "./instrument-market-dialog";
import { initialIndicatorRange } from "@/features/metrics/indicator-timeline";
import { MetricHistoryButton, type HistoryDataset, type HistoryMetric } from "@/features/metrics/metric-history";
import { metricPoints } from "@/features/metrics/metric-history-data";
import { instrumentTrendHistory, MarketPriceFactorCards, MarketTechnicalCard, TrendQualityCard } from "./instrument-market-panels";
import type { MarketBarPeriod } from "./market-chart-period";
import {
  canReadEquityQuote, ConstituentMetricCell, ConstituentSnapshotStatus, useConstituentColumns, useConstituentSnapshot,
} from "./market-constituent-columns";
import { formatMarketNumber, formatMarketPercent, marketTone } from "./market-monitor-client";
import { MarketStockGroupEditor } from "./market-stock-group-editor";
import { cacheStockGroup, stockGroupKey, useStockGroups } from "./market-stock-group-state";
import { defaultMarketTrend, marketTrendQuery, type MarketTrendSettings } from "./market-trend-settings";
import { updateMarketQuery, useMarketQuery } from "./market-workspace-layout";
import { stockListingLabel } from "./stock-listing";

const WealthMarketChart = dynamic(() => import("./wealth-market-chart").then((module) => module.WealthMarketChart), {
  ssr: false, loading: () => <LoadingState>正在打开指数图表…</LoadingState>,
});

type GroupMarket = OpenApiSchemas["StockGroupMarketRead"];
type GroupDialog = { mode: "create" } | { mode: "edit" | "delete"; group: StockWatchlist };
const historyPeriod = 120;

export function MarketStockGroups({ active }: { active: boolean }) {
  const { accessToken, user } = useSession();
  const client = useQueryClient();
  const selectId = useId();
  const location = useMarketQuery();
  const selectedId = location.get("group");
  const member = location.get("member");
  const [trend, setTrend] = useState(defaultMarketTrend);
  const [memberPeriod, setMemberPeriod] = useState<MarketBarPeriod>("day");
  const [dialog, setDialog] = useState<GroupDialog>();
  const opener = useRef<HTMLElement | null>(null);
  const createRef = useRef<HTMLButtonElement>(null);
  const analysisRef = useRef<HTMLElement>(null);
  const memberButtons = useRef(new Map<string, HTMLButtonElement>());
  const account = user?.id ?? "anonymous";
  const listKey = stockGroupKey(account);
  const groups = useStockGroups(active);
  const selected = groups.data?.find((item) => item.id === selectedId) ??
    groups.data?.find((item) => item.is_default) ?? groups.data?.[0];
  const stockSymbols = [...new Set(selected?.items.map(watchlistStockSymbol).filter(Boolean))].sort();
  const selectedMember = member && stockSymbols.includes(member) ? member : undefined;
  const trendQuery = marketTrendQuery(trend);
  const market = useQuery({
    queryKey: ["market-stock-group-index", account, selected?.id, stockSymbols, trendQuery],
    queryFn: ({ signal }) => readWatchlistMarket(accessToken!, selected!.id, historyPeriod, signal, trendQuery),
    enabled: active && Boolean(accessToken && selected && stockSymbols.length),
    staleTime: 60_000,
  });
  const remove = useMutation({
    mutationFn: (id: string) => deleteWatchlist(accessToken!, id),
    onSuccess: (_, id) => {
      client.setQueryData<StockWatchlist[]>(listKey, (items) => items?.filter((item) => item.id !== id));
      void client.invalidateQueries({ queryKey: listKey });
      updateMarketQuery({ group: undefined, member: undefined });
      setDialog(undefined);
    },
  });

  function saveGroup(group: StockWatchlist) {
    cacheStockGroup(client, account, group);
    updateMarketQuery({ group: group.id, member: group.id === selected?.id ? selectedMember : undefined });
    setDialog(undefined);
  }

  function inspectMember(symbol: string) {
    updateMarketQuery({ group: selected?.id, member: symbol });
    if (window.matchMedia("(max-width: 1279px)").matches) {
      requestAnimationFrame(() => analysisRef.current?.focus());
    }
  }

  function returnToGroup() {
    updateMarketQuery({ member: undefined });
    if (selectedMember) requestAnimationFrame(() => memberButtons.current.get(selectedMember)?.focus());
  }

  function openDialog(next: GroupDialog) {
    opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setDialog(next);
  }

  function restoreFocus(event: Event) {
    event.preventDefault();
    const target = opener.current?.isConnected ? opener.current : document.getElementById(selectId) ?? createRef.current;
    target?.focus();
  }

  const createButton = <Button ref={createRef} type="button" onClick={() => openDialog({ mode: "create" })}><Plus aria-hidden="true" />新建股组</Button>;
  const names = new Map(market.data?.members?.flatMap((item) => item.name ? [[item.symbol, item.name] as const] : []));
  if (groups.isPending) return <LoadingState>正在读取自选股组…</LoadingState>;
  if (!groups.data) return <DataPlatformErrorState error={groups.error} onRetry={() => void groups.refetch()} />;

  return <div className="grid min-w-0 gap-4">
    {selected ? <>
      <Card variant="flat" className="min-w-0">
        <CardContent className="flex flex-wrap items-end justify-between gap-3 px-4 py-3 sm:px-6">
          <FieldGroup className="w-full sm:w-auto">
            <Field>
              <FieldLabel htmlFor={selectId}>股组</FieldLabel>
              <Select value={selected.id} onValueChange={(id) => updateMarketQuery({ group: id, member: undefined })}>
                <SelectTrigger id={selectId} className="w-full sm:min-w-56 sm:max-w-80"><SelectValue /></SelectTrigger>
                <SelectContent><SelectGroup>{groups.data.map((item) =>
                  <SelectItem key={item.id} value={item.id}>{item.name}</SelectItem>,
                )}</SelectGroup></SelectContent>
              </Select>
            </Field>
          </FieldGroup>
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="outline" onClick={() => openDialog({ mode: "edit", group: selected })}>
              <Pencil aria-hidden="true" />{selected.is_default ? "编辑成分" : "编辑股组"}
            </Button>
            {selected.is_default ? null : <Button type="button" variant="outline" size="icon" aria-label="删除股组" title="删除股组"
              onClick={() => { remove.reset(); openDialog({ mode: "delete", group: selected }); }}><Trash2 aria-hidden="true" /></Button>}
            {createButton}
          </div>
        </CardContent>
      </Card>
      <WorkspaceSplit columns={selected.items.length ? "left" : "single"}>
        {selected.items.length ? <StockGroupMembers key={selected.id} group={selected} data={market.data} active={active} selected={selectedMember}
          buttons={memberButtons.current} onSelect={inspectMember} /> : null}
        <section ref={analysisRef} tabIndex={-1} aria-label="股组行情分析" className="grid min-w-0 scroll-mt-28 gap-2 focus:outline-none">
          {selectedMember ? <>
            <Button type="button" variant="ghost" size="sm" className="w-fit" onClick={returnToGroup}>
              <ArrowLeft aria-hidden="true" />返回股组走势
            </Button>
            {active ? <Card variant="flat" className="min-w-0"><InlineInstrumentMarket key={selectedMember}
              chartPeriod={memberPeriod} onChartPeriodChange={setMemberPeriod}
              target={{ kind: "stock", symbol: selectedMember, name: names.get(selectedMember) ?? selectedMember,
                listing_board: market.data?.members?.find(item => item.symbol === selectedMember)?.listing_board }} />
            </Card> : null}
          </> : stockSymbols.length ? <StockGroupTrend key={selected.id} data={market.data} pending={market.isPending} error={market.error}
            onRetry={() => void market.refetch()} stockCount={stockSymbols.length}
            trend={trend} setTrend={setTrend} /> :
            <EmptyState title={selected.items.length ? "股组暂无 A 股成分" : "股组还没有成分"}
              action={<Button variant="outline" size="sm" onClick={() => openDialog({ mode: "edit", group: selected })}>添加成分</Button>} />}
        </section>
      </WorkspaceSplit>
    </> : <EmptyState title="还没有自选股组" action={createButton}>添加关注的 A 股，集中查看成分行情和等权走势。</EmptyState>}
    {accessToken && dialog && dialog.mode !== "delete" ?
      <MarketStockGroupEditor group={dialog.mode === "edit" ? dialog.group : undefined} token={accessToken}
        names={names} onClose={() => setDialog(undefined)} onCloseAutoFocus={restoreFocus} onSaved={saveGroup} /> : null}
    {dialog?.mode === "delete" ? <Dialog open onOpenChange={(open) => { if (!open && !remove.isPending) setDialog(undefined); }}>
      <DialogContent onCloseAutoFocus={restoreFocus}>
        <DialogHeader><DialogTitle>删除股组</DialogTitle>
          <DialogDescription>删除「{dialog.group.name}」会同时移除该组的观察条目与备注。</DialogDescription>
        </DialogHeader>
        {remove.isError ? <DataPlatformErrorState error={remove.error} /> : null}
        <DialogFooter>
          <Button variant="outline" disabled={remove.isPending} onClick={() => setDialog(undefined)}>取消</Button>
          <Button variant="destructive" disabled={remove.isPending} onClick={() => remove.mutate(dialog.group.id)}>
            {remove.isPending ? "正在删除…" : "确认删除"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog> : null}
  </div>;
}

function StockGroupTrend({ data, pending, error, onRetry, stockCount, trend, setTrend }: {
  data?: GroupMarket;
  pending: boolean;
  error: unknown;
  onRetry: () => void;
  stockCount: number;
  trend: MarketTrendSettings;
  setTrend: (settings: MarketTrendSettings) => void;
}) {
  const rows = data?.rows ?? [];
  const latest = rows.at(-1);
  const end = data?.trade_date;
  const indexHistory: HistoryDataset = {
    name: "股组等权指数", description: "使用当前股组成分回看的已载入数据", frequency: "日线",
    points: metricPoints(data?.rows ?? [], (row) => row.trade_date, (row) => ({ close: row.close, daily: row.return_ratio })),
  };
  const trendHistory = instrumentTrendHistory(indexHistory.name, data?.rows ?? []);
  const history = (metric: HistoryMetric, value: string) =>
    <MetricHistoryButton subject={indexHistory} metric={metric}>{value}</MetricHistoryButton>;
  const recentStart = latest ? initialIndicatorRange(latest.trade_date).start : undefined;
  const first = rows.find((row) => !recentStart || row.trade_date >= recentStart);
  const interval = latest && first?.close && latest !== first ? latest.close / first.close - 1 : null;
  const daily = latest?.trade_date === end ? latest?.return_ratio ?? null : null;
  const refreshButton = <Button variant="outline" size="sm" onClick={onRetry}>重新加载</Button>;
  return <Card variant="flat" className="min-w-0">
    <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3">
      <div className="grid gap-1.5">
        <CardTitle asChild><h2>等权指数</h2></CardTitle>
        <p className="text-xs text-muted-foreground">
          按当前成分回看{latest ? <> · <time dateTime={latest.trade_date}>{latest.trade_date}</time></> : null}
        </p>
      </div>
    </CardHeader>
    <CardContent className="grid min-w-0 gap-3">
      {pending ? <LoadingState>正在读取成分日线并计算指数…</LoadingState> : error && !data ?
        <DataPlatformErrorState error={error} onRetry={onRetry} /> : data?.status === "unconfigured" ?
        <EmptyState title="暂未配置 TuShare"
          actionItems={[{ label: "查看数据源", href: "/data/sources" }]}>股组与成分已保存。</EmptyState> :
        data?.status === "unavailable" ? <EmptyState title="暂时无法读取指数" action={refreshButton} /> :
        !latest || !data ? <EmptyState title="该区间暂无可计算的日收益" action={refreshButton} /> : <>
          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <GroupMetric label="指数点位" value={history({ key: "close", label: "股组等权指数点位", unit: "number" }, formatMarketNumber(latest.close))} />
            <GroupMetric label="当日涨跌" value={history({ key: "daily", label: "股组等权指数日涨跌", unit: "percent", chart: "bar" }, formatMarketPercent(daily))} className={marketTone(daily)} />
            <GroupMetric label="近 3 个月涨跌" value={history({ key: "close", label: "股组等权指数点位", unit: "number" }, formatMarketPercent(interval))} className={marketTone(interval)} />
            <GroupMetric label="当日有效成分" value={`${data.valid_members} / ${stockCount}`} />
          </dl>
          {data.status === "incomplete" ? <Alert><AlertDescription>
            部分成分行情或历史交易日数据缺失，走势按可用样本计算。
          </AlertDescription></Alert> : null}
          <Tabs defaultValue="trend">
            <TabsList aria-label="股组分析视图">
              <TabsTrigger value="trend">走势</TabsTrigger>
              <TabsTrigger value="indicators">指标与因子</TabsTrigger>
            </TabsList>
            <TabsContent value="trend" className="grid gap-3 data-[state=inactive]:hidden">
              <WealthMarketChart rows={rows} mode="close" trendSettings={trend} onTrendChange={setTrend} />
            </TabsContent>
            <TabsContent value="indicators" className="grid gap-3 data-[state=inactive]:hidden">
              <MarketTechnicalCard quote={latest} analytics={data.analytics} history={trendHistory} />
              <TrendQualityCard quote={latest} history={trendHistory} />
              <MarketPriceFactorCards quote={latest} analytics={data.analytics} />
            </TabsContent>
          </Tabs>
        </>}
    </CardContent>
  </Card>;
}

function GroupMetric({ label, value, className }: { label: string; value: React.ReactNode; className?: string }) {
  return <div className="grid gap-1">
    <dt className="text-xs text-muted-foreground">{label}</dt>
    <dd className={cn("text-lg font-semibold tabular-nums", className)}>{value}</dd>
  </div>;
}

function StockGroupMembers({ group, data, active, selected, buttons, onSelect }: {
  group: StockWatchlist;
  data?: GroupMarket;
  active: boolean;
  selected?: string;
  buttons: Map<string, HTMLButtonElement>;
  onSelect: (symbol: string) => void;
}) {
  const searchId = useId();
  const [search, setSearch] = useState("");
  const quotes = new Map(data?.members?.map((item) => [item.symbol, item] as const));
  const entries = group.items.map((item) => {
    const symbol = watchlistStockSymbol(item);
    return { item, symbol, quote: symbol ? quotes.get(symbol) : undefined };
  });
  const filterable = entries.length > 1;
  const keyword = filterable ? search.trim().toLowerCase() : "";
  const filtered = keyword ? entries.filter(({ item, symbol, quote }) =>
    [symbol, item.symbol, quote?.name].some((value) => value?.toLowerCase().includes(keyword)),
  ) : entries;
  const columns = useConstituentColumns("group");
  const symbols = [...new Set(entries.flatMap(({ symbol }) => symbol && canReadEquityQuote(symbol) ? [symbol] : []))].sort();
  const snapshot = useConstituentSnapshot(symbols, columns.include, data?.trade_date ?? undefined, active && Boolean(data?.trade_date));
  function value(entry: (typeof entries)[number], id: (typeof columns.metrics)[number]["id"]) {
    if (id === "weight") return undefined;
    const value = entry.symbol ? snapshot.data?.items?.[entry.symbol]?.[id] : undefined;
    if (id === "close" || id === "return_ratio") return value ?? entry.quote?.[id];
    return value;
  }
  const changes = entries.flatMap(entry => {
    const change = value(entry, "return_ratio");
    return change == null ? [] : [change];
  });
  const up = changes.filter((change) => change > 0).length;
  const down = changes.filter((change) => change < 0).length;
  return <Card variant="flat" className="min-w-0">
    <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
      <CardTitle asChild><h2>成分股 · {group.items.length}</h2></CardTitle>
      {columns.menu}
      {data?.trade_date ? <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs tabular-nums text-muted-foreground">
        <time dateTime={data.trade_date}>{data.trade_date}</time>
        {changes.length ? <><span className="text-market-rise">涨 {up}</span><span className="text-market-fall">跌 {down}</span>
          <span>平 {changes.length - up - down}</span></> : null}
      </p> : null}
      {filterable ? <Field className="w-full">
        <FieldLabel htmlFor={searchId} className="sr-only">搜索股组成分</FieldLabel>
        <Input type="search" id={searchId} value={search} onChange={(event) => setSearch(event.target.value)}
          placeholder="搜索组内名称或代码" className="h-8" />
      </Field> : null}
    </CardHeader>
    <CardContent className="min-w-0 px-3 pt-0 [&>div]:max-h-[24rem] xl:[&>div]:max-h-[61dvh]">
      {columns.include ? <ConstituentSnapshotStatus data={snapshot.data} fetching={snapshot.isFetching}
        failed={snapshot.isError} retry={() => void snapshot.refetch()} dateLabel={false} /> : null}
      {filtered.length ? <DataTable aria-label="股组成分" rows={filtered} pageSize={25} resetKey={keyword}
        initialSort={{ column: "return_ratio", direction: "descending" }} headerClassName="sticky top-0 z-10 bg-muted" columns={[
          { id: "stock", label: "股票", value: r => r.quote?.name ?? r.symbol ?? r.item.symbol, className: "sticky left-0 z-[1] bg-muted" },
          ...columns.metrics.map(metric => ({
            id: metric.id, label: metric.label, value: (row: (typeof entries)[number]) => value(row, metric.id),
            firstDirection: "descending" as const, className: "whitespace-nowrap text-right",
          })),
        ]}>
        {shown => {
          const inspectable = [...new Set(shown.flatMap(({ symbol }) => symbol ? [symbol] : []))];
          return shown.map(entry => {
          const { item, symbol, quote } = entry;
          const code = symbol ?? item.symbol;
          return <TableRow key={item.id} className={cn(selected === symbol && selected && "bg-muted")}>
            <TableCell className="sticky left-0 z-[1] min-w-28 bg-card py-1.5">
              {symbol ? <Button variant="ghost" size="sm" aria-pressed={selected === symbol}
                ref={(button) => { if (button) buttons.set(symbol, button); else buttons.delete(symbol); }}
                className="h-auto px-1.5 text-left" onClick={() => onSelect(symbol)} onKeyDown={(event) => {
                  if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
                  event.preventDefault();
                  const next = inspectable[inspectable.indexOf(symbol) + (event.key === "ArrowUp" ? -1 : 1)];
                  if (next) buttons.get(next)?.focus();
                }}>
                <span className="grid gap-0.5"><span>{quote?.name ?? code}</span>
                  <span className="text-xs text-muted-foreground">
                    {[quote?.name ? code : null, stockListingLabel(code, quote?.listing_board)].filter(Boolean).join(" · ")}
                  </span></span>
              </Button> : <span className="grid px-1.5">
                <span>{quote?.name ?? code}</span>
                {!symbol || quote?.eligible === false ? <span className="text-xs text-muted-foreground">未纳入 A 股指数</span> : null}
              </span>}
            </TableCell>
            {columns.metrics.map(metric => <ConstituentMetricCell key={metric.id} value={value(entry, metric.id)} format={metric.format} />)}
          </TableRow>;
          });
        }}
      </DataTable> : <EmptyState title="组内没有匹配的股票" />}
    </CardContent>
  </Card>;
}
