"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import { type FormEvent, useState } from "react";

import { marketWorkspaces } from "@/components/layout/main-navigation";
import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { DataPlatformErrorState } from "@/features/data-platform/data-platform-presenters";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import type { DataPlatformClient } from "@/lib/api/data-platform";
import { formatChinaDateTime, todayChinaIsoDate } from "@/lib/time";
import type { FixedDataVersionRead } from "@/types/data-platform";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import { MarketSavedFactors } from "./market-saved-factors";
import { MarketStructurePanel } from "./market-structure-panel";
import { defaultMarketTrend, marketTrendQuery, type MarketTrendSettings } from "./market-trend-settings";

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
type MarketRow = OpenApiSchemas["MarketChartRowRead"];
type QueryRange = { symbol: string; start: string; end: string };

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

function initialRange(symbol: string, detail: FixedDataVersionRead): QueryRange {
  const end = detail.business_time_end?.slice(0, 10) ?? addDays(todayChinaIsoDate(), 1);
  const recent = addDays(end, -120);
  const versionStart = detail.business_time_start?.slice(0, 10);
  return { symbol, start: versionStart && versionStart > recent ? versionStart : recent, end };
}

export function MarketAnalysisWorkspace({ mode, initialSymbol }: { mode: MarketChartMode; initialSymbol?: string }) {
  const { client, isAuthenticated, cacheScope = "anonymous" } = useDataPlatformClient();
  const choices = marketAssetChoices[mode];
  const [type, setType] = useState<AssetType["key"]>(choices[0].key);
  const asset = choices.find((item) => item.key === type) ?? choices[0];
  const linkedSymbol = initialSymbol?.trim().toUpperCase() ?? "";
  const symbol = /^[A-Z0-9][A-Z0-9._-]{0,31}$/.test(linkedSymbol) ? linkedSymbol : asset.example;

  return (
    <PageStack>
      <PageIntroCard
        actionItems={[{ href: `/data/assets?item=${asset.item}`, label: "查看标准数据", variant: "outline" }]}
        description={mode === "indices" ? "查看宽基、行业和主题指数的日线与指标。" : undefined}
        title={marketWorkspaces[mode].label}
      />
      {isAuthenticated && client ? (
        <>
          {mode === "indices" ? <MarketStructurePanel /> : null}
          <MarketLiveLookup key={`${asset.key}:${symbol}`} asset={asset} choices={choices} symbol={symbol} setType={setType} />
          <MarketSelection key={`${cacheScope}:${asset.item}`} asset={asset} symbol={symbol}
            client={client} cacheScope={cacheScope} />
        </>
      ) : <LoginRequiredState>登录后查看有权读取的行情版本。</LoginRequiredState>}
    </PageStack>
  );
}

function MarketLiveLookup({ asset, choices, symbol, setType }: {
  asset: AssetType;
  choices: readonly AssetType[];
  symbol: string;
  setType: (type: AssetType["key"]) => void;
}) {
  const [input, setInput] = useState(symbol);
  const details = useInstrumentMarketDialog();
  const code = input.trim().toUpperCase();
  const valid = (asset.key === "index" ? /^[0-9A-Z]{4,8}\.(SH|SZ|BJ|CSI|WI|SI)$/ : /^\d{6}\.(SH|SZ|BJ)$/).test(code);
  if (!details) return null;
  return <Card>
    <CardContent className="pt-5 sm:pt-6">
      <form className="flex flex-wrap items-start gap-3" onSubmit={(event) => {
        event.preventDefault();
        if (valid) details.open({ kind: asset.key, symbol: code, name: code });
      }}>
        <FieldGroup className="grid max-w-lg gap-3 sm:grid-cols-2">
          {choices.length > 1 ? <Field>
            <FieldLabel htmlFor="market-asset-type">标的类别</FieldLabel>
            <Select value={asset.key} onValueChange={setType}>
              <SelectTrigger className="w-full" id="market-asset-type"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>
                {choices.map((item) => <SelectItem key={item.key} value={item.key}>{item.label}</SelectItem>)}
              </SelectGroup></SelectContent>
            </Select>
          </Field> : null}
          <Field>
            <FieldLabel htmlFor="market-live-symbol">标的代码</FieldLabel>
            <Input id="market-live-symbol" value={input} autoComplete="off" maxLength={16}
              aria-describedby="market-live-hint" onChange={(event) => setInput(event.target.value)} />
            <FieldDescription id="market-live-hint">例如 {asset.example}</FieldDescription>
          </Field>
        </FieldGroup>
        <Button className="sm:mt-6" type="submit" disabled={!valid}>查看最新日线</Button>
      </form>
    </CardContent>
  </Card>;
}

function MarketSelection({ asset, symbol, client, cacheScope }: {
  asset: AssetType;
  symbol: string;
  client: DataPlatformClient;
  cacheScope: string;
}) {
  const [selection, setSelection] = useState<{ item: string; id: string }>();
  const versions = useInfiniteQuery({
    queryKey: ["market-chart-versions", cacheScope, asset.item],
    queryFn: ({ pageParam, signal }) => client.listFixedDataVersions(asset.item, pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.next_cursor,
    retry: false,
  });
  const items = versions.data?.pages.flatMap((page) => page.items) ?? [];
  const selected = items.find(({ id }) => selection?.item === asset.item && selection.id === id);
  const ref = selected ?? (items.length === 1 && !versions.hasNextPage ? items[0] : undefined);
  const detail = useQuery({
    queryKey: ["market-chart-version", cacheScope, ref?.id],
    queryFn: ({ signal }) => client.getFixedDataVersion(ref!.id, signal),
    enabled: Boolean(ref),
    retry: false,
  });

  return (
    <>
      <Card>
        <CardContent className="pt-5 sm:pt-6">
          <FieldGroup className="max-w-xl">
            <Field>
              <FieldLabel htmlFor="market-version">固定行情版本</FieldLabel>
              <Select value={ref?.id ?? ""} onValueChange={(id) => setSelection({ item: asset.item, id })} disabled={!items.length}>
                <SelectTrigger className="w-full" id="market-version"><SelectValue placeholder="选择固定版本" /></SelectTrigger>
                <SelectContent><SelectGroup>
                  {items.map((item) => (
                    <SelectItem key={item.id} value={item.id}>{item.label} · {formatChinaDateTime(item.registered_at)}</SelectItem>
                  ))}
                </SelectGroup></SelectContent>
              </Select>
              {versions.hasNextPage ? (
                <Button className="w-fit" type="button" variant="ghost" size="sm"
                  disabled={versions.isFetchingNextPage} onClick={() => void versions.fetchNextPage()}>
                  {versions.isFetchingNextPage ? "正在加载…" : "加载更多版本"}
                </Button>
              ) : null}
            </Field>
          </FieldGroup>
        </CardContent>
      </Card>
      {versions.isPending ? <LoadingState>正在读取固定行情版本…</LoadingState> : null}
      {versions.isError ? <DataPlatformErrorState error={versions.error} onRetry={() => void versions.refetch()} /> : null}
      {versions.isSuccess && !items.length ? (
        <EmptyState title={`暂无可读的${asset.label}日行情版本`}
          actionItems={[{ href: `/data/assets?item=${asset.item}`, label: "查看标准数据" }]}>
          行情与指标来自已授权的固定数据版本。
        </EmptyState>
      ) : null}
      {items.length && !ref ? <EmptyState title="选择固定版本后查看行情" /> : null}
      {ref && detail.isPending ? <LoadingState>正在读取版本覆盖范围…</LoadingState> : null}
      {detail.isError ? <DataPlatformErrorState error={detail.error} onRetry={() => void detail.refetch()} /> : null}
      {detail.data ? (
        <MarketVersionWorkspace key={`${detail.data.reference.id}:${symbol}`} asset={asset} symbol={symbol}
          detail={detail.data} client={client} cacheScope={cacheScope} />
      ) : null}
    </>
  );
}

function MarketVersionWorkspace({ asset, symbol: initialSymbol, detail, client, cacheScope }: {
  asset: AssetType;
  symbol: string;
  detail: FixedDataVersionRead;
  client: DataPlatformClient;
  cacheScope: string;
}) {
  const [draft, setDraft] = useState(() => initialRange(initialSymbol, detail));
  const [applied, setApplied] = useState<QueryRange>();
  const [trend, setTrend] = useState(defaultMarketTrend);
  const trendQuery = marketTrendQuery(trend);
  const symbol = draft.symbol.trim().toUpperCase();
  const validSymbol = /^[A-Z0-9][A-Z0-9._-]{0,31}$/.test(symbol);
  const validRange = Boolean(draft.start && draft.end && draft.end > draft.start && draft.end <= addDays(draft.start, 366));
  const series = useQuery({
    queryKey: ["market-chart", cacheScope, detail.reference.id, applied, trendQuery],
    queryFn: ({ signal }) => client.getMarketChart(detail.reference.id, applied!, signal, trendQuery),
    enabled: Boolean(applied),
    retry: false,
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!validSymbol || !validRange) return;
    if (applied?.symbol === symbol && applied.start === draft.start && applied.end === draft.end) {
      void series.refetch();
    } else {
      setApplied({ ...draft, symbol });
    }
  }

  return (
    <>
      <Card>
        <CardContent className="pt-5 sm:pt-6">
          <form onSubmit={submit} className="flex flex-col items-start gap-4">
            <FieldGroup className="grid gap-4 sm:grid-cols-3">
              <Field>
                <FieldLabel htmlFor="market-symbol">标的代码</FieldLabel>
                <Input required id="market-symbol" aria-describedby="market-symbol-hint" autoComplete="off"
                  maxLength={32} value={draft.symbol} onChange={(event) => setDraft({ ...draft, symbol: event.target.value })} />
                <FieldDescription id="market-symbol-hint">使用版本中的完整代码，例如 {asset.example}。</FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor="market-start">开始日期</FieldLabel>
                <DatePicker id="market-start" aria-label="开始日期" value={draft.start} onChange={(start) => setDraft({ ...draft, start })} />
              </Field>
              <Field>
                <FieldLabel htmlFor="market-end">结束日期（不含）</FieldLabel>
                <DatePicker id="market-end" aria-label="结束日期（不含）" value={draft.end} onChange={(end) => setDraft({ ...draft, end })} />
              </Field>
            </FieldGroup>
            {!validRange ? <FieldDescription>请选择 1 至 366 天的日期范围。</FieldDescription> : null}
            <Button type="submit" disabled={!validSymbol || !validRange || series.isFetching}>查看行情</Button>
          </form>
        </CardContent>
      </Card>
      {series.isFetching ? <LoadingState>正在读取固定日线…</LoadingState> : null}
      {series.isError ? <DataPlatformErrorState error={series.error} onRetry={() => void series.refetch()} /> : null}
      {series.data && applied ? (
        <MarketObservations
          key={series.data.query_hash} data={series.data} asset={asset} client={client} cacheScope={cacheScope}
          trend={trend} setTrend={setTrend}
        />
      ) : null}
    </>
  );
}

function MarketObservations({ data, asset, client, cacheScope, trend, setTrend }: {
  data: OpenApiSchemas["MarketChartRead"];
  asset: AssetType;
  client: DataPlatformClient;
  cacheScope: string;
  trend: MarketTrendSettings;
  setTrend: (trend: MarketTrendSettings) => void;
}) {
  const last = data.rows.at(-1);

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
            <TabsTrigger value="price">日 K</TabsTrigger>
            <TabsTrigger value="indicators">技术指标</TabsTrigger>
            <TabsTrigger value="factors">因子</TabsTrigger>
          </TabsList>
          <TabsContent value="price">
            {data.rows.length ? (
              <>
                <WealthMarketChart rows={data.rows} mode="price" priceDecimals={asset.key === "fund" ? 3 : 2}
                  trendSettings={trend} onTrendChange={setTrend} />
                <ObservationsTable rows={data.rows} mode="price" />
              </>
            ) : <EmptyState title="该标的在所选日期内没有日线">可核对代码、版本和日期范围后重试。</EmptyState>}
          </TabsContent>
          <TabsContent value="indicators" className="flex flex-col gap-3">
            <div>
              <h3 className="font-medium">RSI20</h3>
              <p className="text-sm text-muted-foreground">MA 与 RSI 按所选日期内的有效日线计算，预热不足时留空。</p>
            </div>
            {data.rows.some((row) => row.rsi_20 !== null) ? (
              <WealthMarketChart rows={data.rows} mode="rsi" />
            ) : <EmptyState title="样本不足以显示 RSI20">完整窗口至少需要 21 个收盘价。</EmptyState>}
            {data.rows.length ? <ObservationsTable rows={data.rows} mode="indicators" /> : null}
          </TabsContent>
          <TabsContent value="factors" className="flex flex-col gap-5">
            <div>
              <h3 className="font-medium">五期价格动量</h3>
              <p className="text-sm text-muted-foreground">衡量同一行情版本内跨五期的收盘价变化。</p>
              {data.rows.some((row) => row.price_momentum_5 !== null) ? (
                <WealthMarketChart rows={data.rows} mode="momentum" />
              ) : <EmptyState title="样本不足以显示五期动量">完整窗口至少需要 6 个收盘价。</EmptyState>}
              {data.rows.length ? <ObservationsTable rows={data.rows} mode="momentum" /> : null}
            </div>
            {asset.key === "stock" ? <MarketSavedFactors client={client} cacheScope={cacheScope} symbol={data.symbol} /> : null}
          </TabsContent>
        </Tabs>
      </CardContent>
    </Card>
  );
}

function ObservationsTable({ rows, mode }: { rows: MarketRow[]; mode: "price" | "indicators" | "momentum" }) {
  const [page, setPage] = useState(0);
  const pageSize = 15;
  const fields = mode === "price"
    ? ([["open", "开盘"], ["high", "最高"], ["low", "最低"], ["close", "收盘"], ["volume", "成交量"], ["amount", "成交额"]] as const)
    : mode === "indicators" ? ([["sma_5", "MA5"], ["sma_20", "MA20"], ["rsi_20", "RSI20"]] as const)
    : ([["price_momentum_5", "五期价格动量"]] as const);
  const slice = rows.slice(Math.max(0, rows.length - (page + 1) * pageSize), rows.length - page * pageSize).reverse();

  return (
    <details className="min-w-0 text-sm">
      <summary className="cursor-pointer py-2 font-medium">查看数值明细</summary>
      <div className="hidden sm:block">
        <Table aria-label="按日观测值">
          <TableHeader><TableRow>
            <TableHead>日期</TableHead>
            {fields.map(([field, label]) => <TableHead key={field} className="text-right">{label}</TableHead>)}
          </TableRow></TableHeader>
          <TableBody>
            {slice.map((row) => <TableRow key={row.trade_date}>
              <TableCell>{row.trade_date}</TableCell>
              {fields.map(([field]) => <TableCell key={field} className="text-right tabular-nums">{formatValue(row[field], mode === "momentum")}</TableCell>)}
            </TableRow>)}
          </TableBody>
        </Table>
      </div>
      <ul aria-label="按日观测值" className="divide-y sm:hidden">
        {slice.map((row) => <li key={row.trade_date} className="py-2">
          <p className="font-medium">{row.trade_date}</p>
          <dl className="grid grid-cols-2 gap-x-3 gap-y-1">
            {fields.map(([field, label]) => <div key={field} className="flex justify-between gap-2">
              <dt className="text-muted-foreground">{label}</dt><dd className="tabular-nums">{formatValue(row[field], mode === "momentum")}</dd>
            </div>)}
          </dl>
        </li>)}
      </ul>
      {rows.length > pageSize ? <div className="flex gap-2 pt-2">
        <Button type="button" size="sm" variant="outline" disabled={!page} onClick={() => setPage(page - 1)}>较新</Button>
        <Button type="button" size="sm" variant="outline" disabled={(page + 1) * pageSize >= rows.length} onClick={() => setPage(page + 1)}>较早</Button>
      </div> : null}
    </details>
  );
}
