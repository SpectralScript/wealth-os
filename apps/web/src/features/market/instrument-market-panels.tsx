"use client";

import { useStockLabel } from "./stock-label";
import { DivergingValue } from "@/features/metrics/diverging-value";
import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import { useId, useMemo, type ReactNode } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { FactGrid } from "@/components/ui/fact-grid";
import { WorkspaceSplit } from "@/components/layout/page-layout";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { TableCell, TableHead, TableRow } from "@/components/ui/table";
import { DataTable } from "@/components/ui/data-table";
import { useSession } from "@/features/auth/session-context";
import { MetricChartButton, MetricHistoryButton, type HistoryDataset, type HistoryMetric, type HistorySubject } from "@/features/metrics/metric-history";
import { readMetricHistoryPage, shiftHistoryDate } from "@/features/metrics/metric-history-query";
import { technicalPriceMetrics } from "@/features/metrics/metric-series-catalog";
import { trendMetricPoints } from "@/features/metrics/metric-history-data";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { readWatchlistConstituents } from "@/lib/api/watchlists";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import {
  formatMarketNumber, formatMarketPercent, readInstrumentMarketDetail, readMarketConstituents, readSectorBoardConstituents,
  type MarketDetailSection, type MarketKind,
} from "./market-monitor-client";
import {
  canReadEquityQuote, ConstituentMetricCell, StockSnapshotStatus, useConstituentColumns, useStockSnapshot,
} from "./stock-columns";
import { MarketPageQuotes, marketPageQuoteKey, pageQuoteTarget, quoteSourceLabel } from "./market-page-quotes";
import { MarketBoardHeader } from "./market-board-layout";
import { MarketSavedFactors } from "./market-saved-factors";
import { describeRegressionFit, formatTrendQuality, formatTrendSlope } from "./market-trend-presentation";
import { stockBoardLabel, stockListingLabel, type StockListingBoard } from "./stock-listing";
import type { SectorBoardTarget } from "./market-board-targets";

type Detail = OpenApiSchemas["InstrumentMarketDetailRead"];
type Field = OpenApiSchemas["InstrumentMarketFieldRead"];
type Analytics = OpenApiSchemas["MarketPriceAnalyticsRead"];
export type MarketQuote = OpenApiSchemas["MarketMonitorBar"] | OpenApiSchemas["EqualWeightPointRead"];
type TrendQuote = Pick<MarketQuote, "trade_date" | "trend">;
export type MarketInstrumentTarget = {
  kind: MarketKind | "equal-weight"; symbol: string; name: string;
  listing_board?: StockListingBoard | null;
  board?: SectorBoardTarget;
};
export type StockGroupTarget = { kind: "stock-group"; symbol: string; name: string; listing_board?: never };

const compact = new Intl.NumberFormat("zh-CN", { notation: "compact", maximumFractionDigits: 2 });
const perUnit = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4, minimumFractionDigits: 2 });
const rate = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2, minimumFractionDigits: 2 });

const fieldLabels: Record<string, string> = {
  name: "简称", fullname: "全称", area: "注册地区", industry: "行业", market: "上市板块",
  list_date: "上市日期", delist_date: "退市日期", publisher: "发布机构", category: "指数类别",
  base_date: "基日", base_point: "基点", weight_rule: "加权方式",
  management: "基金管理人", custodian: "基金托管人", fund_type: "基金类型", invest_type: "投资类型",
  benchmark: "业绩比较基准", found_date: "成立日期", m_fee: "管理费率", c_fee: "托管费率",
  pe: "市盈率", pe_ttm: "市盈率 TTM", pb: "市净率", ps_ttm: "市销率 TTM", dv_ttm: "股息率 TTM",
  total_mv: "总市值", circ_mv: "流通市值", float_mv: "流通市值", turnover_rate: "换手率", volume_ratio: "量比",
  eps: "基本每股收益", roe: "净资产收益率", grossprofit_margin: "销售毛利率",
  netprofit_yoy: "归母净利润同比", debt_to_assets: "资产负债率",
  unit_nav: "单位净值", accum_nav: "累计净值", adj_nav: "复权净值", net_asset: "资产净值",
};

export const marketAmount = (value: number | null | undefined) => value == null ? "—" : `${compact.format(value)}元`;

function fieldValue({ value, unit }: Field) {
  if (typeof value === "string") return value;
  if (unit === "ratio") return rate.format(value);
  if (unit === "cny") return marketAmount(value);
  if (unit === "cny_per_unit") return `${perUnit.format(value)} 元`;
  if (unit === "multiple") return `${formatMarketNumber(value)} 倍`;
  return formatMarketNumber(value);
}

export function useInstrumentMarketDetail(
  target: MarketInstrumentTarget, section: MarketDetailSection, enabled = true,
) {
  const { accessToken, user } = useSession();
  return useQuery({
    queryKey: ["market-instrument-detail", user?.id, target.kind, target.symbol, section],
    queryFn: ({ signal }) => readInstrumentMarketDetail(accessToken!, target.kind as MarketKind, target.symbol, section, signal),
    enabled: enabled && !!accessToken && target.kind !== "equal-weight",
    staleTime: 5 * 60_000,
    refetchInterval: ({ state }) => state.data?.stock_themes?.status === "loading" ? 20_000 : false,
    retry: false,
  });
}

function DetailFields({ fields = [], listingBoard, history, industry }: {
  fields?: Field[]; listingBoard?: StockListingBoard | null; history?: HistorySubject; industry?: Detail["industry"];
}) {
  const board = stockBoardLabel(listingBoard);
  const profileFields = industry?.level_one_name || industry?.level_two_name
    ? fields.filter(field => field.code !== "industry") : fields;
  const facts = profileFields.map((field) => {
    const label = fieldLabels[field.code] ?? field.code;
    const value = (field.code === "market" ? board : undefined) ?? fieldValue(field);
    const units: Record<string, HistoryMetric["unit"]> = { ratio: "percent", cny: "amount", cny_per_unit: "price" };
    return { label, value: typeof field.value === "number" && history
      ? <MetricHistoryButton subject={history} metric={{ key: field.code, label, unit: units[field.unit] ?? "number" }}>{value}</MetricHistoryButton>
      : value };
  });
  if (board && !fields.some(field => field.code === "market")) facts.push({ label: fieldLabels.market, value: board });
  if (industry) {
    const unknown = industry.status === "loading" || industry.status === "partial" ? "待核对" : "未分类";
    facts.push({ label: "申万一级行业", value: industry.level_one_name ?? unknown },
      { label: "申万二级行业", value: industry.level_two_name ?? unknown });
    if (industry.as_of) facts.push({ label: "行业归属日期", value: industry.as_of });
  }
  return <FactGrid facts={facts} />;
}

function DataCard({ title, subtitle, children }: { title: string; subtitle?: string; children: ReactNode }) {
  return <Card variant="flat">
    <MarketBoardHeader title={title} meta={subtitle} headingLevel={3} />
    <CardContent>{children}</CardContent>
  </Card>;
}

type DetailQuery = UseQueryResult<Detail, Error>;

const noData = {
  empty: "所选标的暂无这项数据",
  unavailable: "数据源暂时无法读取",
  unconfigured: "TuShare 数据源尚未启用",
  permission: "当前数据源凭据缺少此接口权限",
  unsupported: "当前来源暂无此项覆盖",
};

function DetailCard({ title, query, dateLabel = "数据日期", children, unsupportedTitle }: {
  title: string; query: DetailQuery; dateLabel?: string; children?: (data: Detail) => ReactNode;
  unsupportedTitle?: string;
}) {
  const data = query.data;
  const subtitle = data?.status === "ok" ? [
    data.source,
    data.observation_date ? `${dateLabel} ${data.observation_date}` : null,
    data.published_date ? `公告 ${data.published_date}` : null,
  ].filter(Boolean).join(" · ") : undefined;
  return <DataCard title={title} subtitle={subtitle}>
    {query.isPending ? <LoadingState>正在读取{title}…</LoadingState> : null}
    {query.isError ? <EmptyState title={noData.unavailable}
      action={<Button variant="outline" size="sm" onClick={() => void query.refetch()}>重试</Button>} /> : null}
    {data?.status === "ok" ? (children ? children(data) : <DetailFields fields={data.fields} listingBoard={data.listing_board} industry={data.industry} />) : null}
    {data && data.status !== "ok" ? (
      <EmptyState title={data.status === "unsupported" && unsupportedTitle ? unsupportedTitle : noData[data.status]}
        action={data.status === "unavailable" ? (
          <Button variant="outline" size="sm" onClick={() => void query.refetch()}>重试</Button>
        ) : undefined}
        actionItems={data.status === "unconfigured" || data.status === "permission" ? [
          { href: "/data/sources", label: "查看数据源" },
        ] : undefined} />
    ) : null}
  </DataCard>;
}

export type ConstituentView = { keyword: string; page: number; pageSize?: number };

export function sectorBoardDetailQuery(token: string | null | undefined, userId: string | undefined, board?: SectorBoardTarget) {
  return {
    queryKey: ["market-board-constituents", userId, board?.boardKind, board?.symbol],
    queryFn: ({ signal }: { signal: AbortSignal }) => readSectorBoardConstituents(token!, board!.boardKind, board!.symbol, signal),
    staleTime: 5 * 60_000,
    retry: false,
  };
}

export function InstrumentConstituentsPanel({ target, tradeDate, view, onChange, onOpen }: {
  target: MarketInstrumentTarget | StockGroupTarget | SectorBoardTarget;
  tradeDate?: string;
  view: ConstituentView;
  onChange: (view: ConstituentView) => void;
  onOpen: (target: MarketInstrumentTarget) => void;
}) {
  const { accessToken, user } = useSession();
  const equal = target.kind === "equal-weight";
  const stockGroup = target.kind === "stock-group";
  const day = equal ? tradeDate : undefined;
  const board = target.kind === "board" ? target : undefined;
  const query = useQuery<Detail>(board ? {
    ...sectorBoardDetailQuery(accessToken, user?.id, board), enabled: Boolean(accessToken),
  } : {
    queryKey: stockGroup ? ["market-stock-group-constituents", user?.id ?? "anonymous", target.symbol] :
      ["market-constituents", user?.id, target.symbol, day],
    queryFn: ({ signal }) => stockGroup ? readWatchlistConstituents(accessToken!, target.symbol, signal) :
      readMarketConstituents(accessToken!, target.symbol, day, signal),
    enabled: Boolean(accessToken) && (!equal || Boolean(day)),
    staleTime: stockGroup ? 60_000 : 5 * 60_000,
    retry: false,
  });
  if (equal && !day) return <DataCard title="成分名单">
    <EmptyState title="暂无已确认的等权样本">成分与对应收盘日的有效样本一致。</EmptyState>
  </DataCard>;
  return <DetailCard title="成分名单" query={query} dateLabel={equal || stockGroup ? "样本交易日" : "成分快照日"}
    unsupportedTitle={target.symbol.endsWith(".WI") ? "当前数据源未提供万得成分名单" : undefined}>
    {(data) => <>
      {board?.index?.relationship === "defines_membership" ? <p className="mb-2 text-xs text-muted-foreground">成分来自发布指数</p> : null}
      <Constituents data={data} view={view} onChange={onChange} onOpen={onOpen} />
    </>}
  </DetailCard>;
}

const constituentPageSize = 25;

function Constituents({ data, view, onChange, onOpen }: {
  data: Detail;
  view: ConstituentView;
  onChange: (view: ConstituentView) => void;
  onOpen: (target: MarketInstrumentTarget) => void;
}) {
  const searchId = useId();
  const stockLabel = useStockLabel();
  const members = useMemo(() => (data.constituents ?? []).map(member => {
    const name = stockLabel(member.symbol, member.name, "CN", "name");
    return name === member.symbol ? { ...member, name: null } : { ...member, name };
  }), [data.constituents, stockLabel]);
  const keyword = view.keyword.trim().toUpperCase();
  const matching = members.filter((member) => member.symbol.includes(keyword) || member.name?.toUpperCase().includes(keyword));
  const stockGroup = data.constituent_basis === "stock_group";
  const weightedSample = data.constituent_basis === "equal_weight_sample";
  const hasIndustry = data.constituent_basis === "industry_membership" || members.some(member => member.industry != null);
  const hasWeight = !stockGroup && data.constituent_basis !== "industry_membership" && members.some((member) => member.weight != null);
  const columns = useConstituentColumns(stockGroup ? "group" : "index", hasWeight ? weightedSample ? "等权系数" : "权重" : undefined);
  const symbols = useMemo(() => [...new Set(members.map(member => member.symbol).filter(canReadEquityQuote))].sort(), [members]);
  const sampleDay = weightedSample ? data.observation_date ?? undefined : undefined;
  const quotes = useStockSnapshot(symbols, columns.include, sampleDay,
    data.constituent_basis !== "equal_weight_sample" || Boolean(sampleDay));
  const quoteDate = quotes.data?.trade_date;
  const value = (member: (typeof members)[number], id: (typeof columns.metrics)[number]["id"]) =>
    id === "weight" ? member.weight : quotes.data?.items?.[member.symbol]?.[id];
  const missingNames = members.filter((member) => !member.name).length;
  return <ContentLayout layout="grid" spacing="compact">
    <InlineGroup justify="between">
      <FieldGroup className="w-full sm:w-64">
        <Field>
          <FieldLabel htmlFor={searchId} className="sr-only">筛选成分股</FieldLabel>
          <Input id={searchId} type="search" placeholder="搜索股票代码或名称" value={view.keyword}
            onChange={(event) => onChange({ ...view, keyword: event.target.value, page: 0 })} />
        </Field>
      </FieldGroup>
      <p role="status" className="text-xs tabular-nums text-muted-foreground">
        {keyword ? `匹配 ${matching.length} / ${members.length} 只` : `共 ${members.length} 只`}
        {missingNames ? ` · ${missingNames} 只名称未收录` : ""}
      </p>
      {columns.menu}
    </InlineGroup>
    {columns.include ? <StockSnapshotStatus data={quotes.data} fetching={quotes.isFetching} failed={quotes.isError}
      retry={() => void quotes.refetch()} dateLabel={quoteDate !== sampleDay || !sampleDay} /> : null}
    {weightedSample ? <p className="text-xs text-muted-foreground">
      样本等权系数为 1／当日有效样本数。
    </p> : null}
    {matching.length ? <DataTable aria-label="成分股名单" containerClassName="max-h-[min(45dvh,26rem)]" headerClassName="sticky top-0 z-10 bg-muted" rows={matching} pageSize={constituentPageSize} controlledPageSize={view.pageSize}
      pageIndex={view.page} onPageChange={page => onChange({ ...view, page })} onPageSizeChange={pageSize => onChange({ ...view, pageSize, page: 0 })}
      columns={[
        { id: "symbol", label: "股票代码", value: r => r.symbol, className: "w-28 min-w-28 whitespace-nowrap bg-muted sm:sticky sm:left-0 sm:z-[1]" },
        { id: "name", label: "股票名称", value: r => r.name, className: "sticky left-0 z-[1] min-w-28 border-r bg-muted sm:left-28" },
        ...(hasIndustry ? [
          { id: "industry-one", label: "申万一级行业", value: (row: (typeof members)[number]) => row.industry?.level_one_name, className: "min-w-24" },
          { id: "industry-two", label: "申万二级行业", value: (row: (typeof members)[number]) => row.industry?.level_two_name, className: "min-w-24" },
        ] : []),
        ...columns.metrics.map(metric => ({
          id: metric.id, label: metric.label, value: (row: (typeof members)[number]) => value(row, metric.id),
          firstDirection: "descending" as const, className: "whitespace-nowrap text-right",
        })),
      ]}>
      {shown => <MarketPageQuotes targets={data.constituent_basis !== "equal_weight_sample" &&
        columns.include && columns.include !== "indicators"
        ? shown.filter(item => canReadEquityQuote(item.symbol)).map(item => pageQuoteTarget("stock", item.symbol)) : []}>
        {current => shown.map(item => {
          const quote = current[marketPageQuoteKey("stock", item.symbol)];
          return <TableRow key={item.symbol}>
        <TableCell className="whitespace-nowrap bg-card sm:sticky sm:left-0 sm:z-[1]">
          {canReadEquityQuote(item.symbol) ? (
            <Button variant="link" className="h-auto p-0 tabular-nums" size="sm"
              onClick={() => onOpen({ kind: "stock", name: item.name || item.symbol, symbol: item.symbol,
                listing_board: item.listing_board })}>{item.symbol}</Button>
          ) : item.symbol}
        </TableCell>
        <TableCell className="sticky left-0 z-[1] border-r bg-card sm:left-28">
          <span className="block">{item.name || "未收录"}</span>
          <span className="block whitespace-nowrap text-xs text-muted-foreground">
            {stockListingLabel(item.symbol, item.listing_board)}
          </span>
          {quote ? <span className="block whitespace-nowrap text-xs text-muted-foreground">
            {quote.trade_date} · {quoteSourceLabel(quote)}
          </span> : null}
        </TableCell>
        {hasIndustry ? <>
          <TableCell>{item.industry?.level_one_name ?? "—"}</TableCell>
          <TableCell>{item.industry?.level_two_name ?? "—"}</TableCell>
        </> : null}
        {columns.metrics.map(metric => <ConstituentMetricCell key={metric.id}
          value={quote && metric.id in quote ? quote[metric.id as keyof typeof quote] as number | null | undefined : value(item, metric.id)}
          format={metric.format} />)}
      </TableRow>;
        })}
      </MarketPageQuotes>}
    </DataTable> : <EmptyState title="没有匹配的成分股"
      action={<Button variant="outline" size="sm" onClick={() => onChange({ ...view, keyword: "", page: 0 })}>清除筛选</Button>} />}
  </ContentLayout>;
}

function NavHistory({ data, target }: { data: Detail; target: MarketInstrumentTarget }) {
  const history = data.nav_history ?? [];
  return <ContentLayout layout="grid">
    <DetailFields fields={data.fields} history={indicatorSubject(target, "reports", data.published_date)} />
    {history.length ? (
      <DataTable aria-label="最近单位净值" rows={history} pageSize={15} initialSort={{ column: 0, direction: "descending" }}
        columns={[
          { label: "净值日期", value: r => r.observation_date },
          { label: "公告日期", value: r => r.published_date },
          { label: "单位净值（元）", value: r => r.unit_nav, className: "text-right" },
        ]}>
        {(shown) => shown.map((row) => <TableRow key={row.observation_date}>
            <TableCell>{row.observation_date}</TableCell><TableCell>{row.published_date}</TableCell>
            <TableCell className="text-right tabular-nums">{perUnit.format(row.unit_nav)}</TableCell>
          </TableRow>)}
      </DataTable>
    ) : null}
  </ContentLayout>;
}

export function InstrumentProfilePanel({ target, profile, quote, startDate, onOpen }: {
  target: MarketInstrumentTarget;
  profile: DetailQuery;
  quote?: MarketQuote;
  startDate?: string;
  onOpen?: (target: SectorBoardTarget) => void;
}) {
  const reports = useInstrumentMarketDetail(target, "reports", target.kind !== "index");
  if (target.kind === "equal-weight") {
    const equal = quote && "constituents" in quote ? quote : undefined;
    return <DataCard title="编制口径" subtitle="WealthQuant · TuShare">
      <FactGrid facts={[
        { label: "起算日期", value: startDate ?? "—" },
        { label: "基点", value: "1,000" },
        { label: "有效样本", value: equal ? `${equal.constituents.toLocaleString("zh-CN")} 只` : "—" },
        { label: "全天停牌", value: equal ? `${equal.suspended} 只` : "—" },
        { label: "数据日期", value: equal?.trade_date ?? "—" },
      ]} />
      <p className="mt-4 text-sm text-muted-foreground">
        以历史上市区间重建股票池，排除上市首日与全天停牌，退市生效日退出。用除权昨收计算股票日收益，再对有效样本等权链式计算。
      </p>
    </DataCard>;
  }
  if (target.kind === "index") return <DetailCard title="基本资料" query={profile} />;
  const title = target.kind === "stock" ? "最新财务指标" : "净值记录";
  return <WorkspaceSplit asChild columns="balanced"><section aria-label="标的资料">
    <DetailCard title="基本资料" query={profile} />
    <DetailCard title={title} query={reports} dateLabel={target.kind === "stock" ? "报告期" : "净值日"}>
      {(data) => target.kind === "fund" ? <NavHistory data={data} target={target} /> : <DetailFields fields={data.fields} history={indicatorSubject(target, "reports", data.published_date)} />}
    </DetailCard>
    {target.kind === "stock" ? <div className="min-w-0 lg:col-span-2">
      <StockThemePanel profile={profile} onOpen={onOpen} />
    </div> : null}
  </section></WorkspaceSplit>;
}

function StockThemePanel({ profile, onOpen }: {
  profile: DetailQuery;
  onOpen?: (target: SectorBoardTarget) => void;
}) {
  const directory = profile.data?.stock_themes;
  const rows = directory?.items ?? [];
  const summary = directory?.as_of ? `观察日 ${directory.as_of} · 已核对 ${directory.checked_themes ?? 0} / ${directory.configured_themes ?? 0} 个题材` : undefined;
  return <DataCard title="关联题材" subtitle={summary}>
    {profile.isPending || directory?.status === "loading" ? <LoadingState>正在核对题材指数成分…</LoadingState>
      : profile.isError ? <EmptyState title="暂时无法读取关联题材"
        action={<Button variant="outline" size="sm" onClick={() => void profile.refetch()}>重试</Button>} />
      : rows.length ? <DataTable aria-label="关联题材板块" scrollLabel="滚动查看关联题材"
        rows={rows} pageSize={12} columns={[
          { label: "题材板块", value: row => row.name },
          { label: "来源指数代码", value: row => row.symbol },
          { label: "成分快照日", value: row => row.membership_date },
        ]}>
        {shown => shown.map(row => <TableRow key={row.symbol}>
          <TableCell className="min-w-28">{onOpen ? <Button variant="link" size="sm" className="h-auto p-0 text-left"
            onClick={() => onOpen({ kind: "board", boardKind: "theme", symbol: row.symbol, name: row.name })}>{row.name}</Button> : row.name}</TableCell>
          <TableCell className="whitespace-nowrap tabular-nums">{row.symbol}</TableCell>
          <TableCell className="whitespace-nowrap tabular-nums">{row.membership_date}</TableCell>
        </TableRow>)}
      </DataTable>
      : <EmptyState title={directory?.status === "ok" ? "暂无关联题材"
        : profile.data?.status === "unconfigured" ? "TuShare 数据源尚未启用" : "暂无已核验的关联题材"} />}
    {directory?.status === "partial" ? <p className="mt-2 text-xs text-muted-foreground">部分题材成分待核对，已确认的关联先行展示。</p> : null}
  </DataCard>;
}

function indicatorSubject(target: MarketInstrumentTarget, scope: "reports" | "quotes" | "price", asOf?: string | null): HistorySubject | undefined {
  if (target.kind === "equal-weight") return undefined;
  return { scope, symbol: target.symbol, name: target.name, kind: target.kind, asOf: asOf ?? undefined };
}

export function instrumentTrendHistory(name: string, rows: readonly TrendQuote[]): HistoryDataset {
  return {
    name, description: "当前技术设置下已载入的行情观测", frequency: "日线",
    points: trendMetricPoints(rows),
  };
}

export function InstrumentMetricsPanel({ target, quote, quotes, trendQuery, analytics, loading, pricing }: {
  target: MarketInstrumentTarget; quote?: MarketQuote; quotes: readonly MarketQuote[]; trendQuery: Record<string, string>; analytics?: Analytics | null; loading: boolean;
  pricing?: Pick<HistorySubject, "adjustment" | "adjustmentAnchor">;
}) {
  const metrics = useInstrumentMarketDetail(target, target.kind === "fund" ? "reports" : "metrics");
  const subject = indicatorSubject(target, "price", quote?.trade_date);
  const priceHistory = subject ? { ...subject, ...pricing } : undefined;
  const history = priceHistory ? { ...priceHistory, trend: trendQuery } : instrumentTrendHistory(target.name, quotes);
  return <WorkspaceSplit asChild columns="balanced"><section aria-label="标的指标">
    <ContentLayout layout="grid">
      <MarketTechnicalCard quote={quote} analytics={analytics} loading={loading} fund={target.kind === "fund"} history={history} priceHistory={priceHistory} />
      <TrendQualityCard quote={quote} loading={loading} history={history} />
    </ContentLayout>
    {priceHistory ? <InstrumentPriceMetrics subject={priceHistory} dailyVolume={quote && "volume" in quote ? quote.volume : undefined} /> : null}
    {target.kind !== "equal-weight" ? <div className="lg:col-span-2"><DetailCard
      title={target.kind === "fund" ? "净值指标" : "估值与交易指标"} query={metrics}
      dateLabel={target.kind === "fund" ? "净值日" : "交易日"}>
      {(data) => <DetailFields fields={data.fields} history={indicatorSubject(target,
        target.kind === "fund" ? "reports" : "quotes", data.published_date ?? data.observation_date)} />}
    </DetailCard></div> : null}
  </section></WorkspaceSplit>;
}

const compactVolume = new Intl.NumberFormat("zh-CN", { notation: "compact", maximumFractionDigits: 2 });

function InstrumentPriceMetrics({ subject, dailyVolume }: { subject: HistorySubject; dailyVolume?: number | null }) {
  const { accessToken, user } = useSession();
  const day = subject.asOf;
  const query = useQuery({
    queryKey: ["instrument-technical-snapshot", user?.id, subject.kind, subject.symbol, day, subject.adjustment, subject.adjustmentAnchor],
    queryFn: ({ signal }) => readMetricHistoryPage(accessToken!, subject, shiftHistoryDate(day!, 1), signal),
    enabled: Boolean(accessToken && day), staleTime: 180_000, retry: false,
  });
  const values = query.data?.points?.find((point) => point.date === day)?.values;
  const failed = query.isError || query.data?.status === "unavailable";
  return <PriceMetricCards subject={subject} day={day} kind={subject.kind} dailyVolume={dailyVolume} values={values}
    pending={query.isPending} failed={failed} onRetry={() => void query.refetch()} />;
}

export function PriceMetricCards({ subject, day, kind, dailyVolume, values, pending, failed, onRetry }: {
  subject: HistorySubject | HistoryDataset; day?: string; kind?: HistorySubject["kind"]; dailyVolume?: number | null;
  values?: Record<string, number | null>; pending: boolean; failed?: boolean; onRetry?: () => void;
}) {
  const closeOnly = "points" in subject;
  const priceUnit = kind === "index" ? "index" : "price";
  const { macd, atr, priorHigh, breakout, relative, volume } = technicalPriceMetrics(priceUnit);
  const priceSuffix = priceUnit === "index" ? "点" : "元";
  const render = (metric: HistoryMetric) => {
    const value = values?.[metric.key] ?? (metric.key === volume.key ? dailyVolume : undefined);
    const text = value == null ? "—" : metric.unit === "points" ? `${formatMarketNumber(value * 100, true)} 个百分点`
      : metric.unit === "percent" ? formatMarketPercent(value) : metric.unit === "volume"
        ? `${compactVolume.format(value)}${kind === "fund" ? "份" : kind === "stock" ? "股" : ""}`
        : `${perUnit.format(value)} ${priceSuffix}`;
    return { label: metric.label, value: <MetricHistoryButton subject={day ? subject : undefined} metric={metric}>{text}</MetricHistoryButton> };
  };
  return <DataCard title="动量、波动与相对强弱" subtitle={day ? `${day} 收盘 · 日线` : "日线"}>
    {!day && !pending ? <EmptyState title="暂无可计算的日线数据" /> : pending
      ? <LoadingState>正在读取动量、波动与相对收益…</LoadingState> : <ContentLayout layout="grid">
      {failed ? <EmptyState title="暂时无法读取技术指标"
        action={<Button type="button" size="sm" variant="outline" onClick={onRetry}>重试指标</Button>} />
        : !values ? <p className="text-xs text-muted-foreground" role="status">该交易日暂无可核对的指标数据。</p> : null}
      <section className="grid min-w-0 gap-2" aria-label="MACD 指标">
        <InlineGroup justify="between">
          <h4 className="text-sm font-semibold">MACD（12、26、9）</h4>
          <MetricChartButton title="MACD 历史走势" initial={macd.map((metric) => ({ subject, metric }))}>查看 MACD 图表</MetricChartButton>
        </InlineGroup>
        <FactGrid facts={macd.map(render)} />
        <p className="text-xs text-muted-foreground">按行情收盘价计算，柱值为 DIF − DEA。</p>
      </section>
      {!closeOnly ? <section className="grid min-w-0 gap-2 border-t pt-3" aria-label="波动、突破与成交">
        <h4 className="text-sm font-semibold">波动、突破与成交</h4>
        <FactGrid facts={[atr, priorHigh, breakout, volume].map(render)} />
        <p className="text-xs text-muted-foreground">此前 20 日最高价排除当日，距离为正表示收盘突破。</p>
      </section> : null}
      <section className="grid min-w-0 gap-2 border-t pt-3" aria-label="相对强弱">
        <h4 className="text-sm font-semibold">相对强弱 · 对比沪深 300</h4>
        <FactGrid facts={relative.map(render)} />
        <p className="text-xs text-muted-foreground">按共同交易日计算相对累计对数收益，以百分点展示。</p>
      </section>
    </ContentLayout>}
  </DataCard>;
}

export function MarketTechnicalCard({ quote, analytics, loading = false, fund = false, history, priceHistory }: {
  quote?: TrendQuote; analytics?: Analytics | null; loading?: boolean; fund?: boolean;
  history?: HistoryDataset | HistorySubject; priceHistory?: HistoryDataset | HistorySubject;
}) {
  const trend = quote?.trend;
  return <DataCard title="技术指标" subtitle={quote ? `${quote.trade_date} 收盘 · 当前行情口径` : undefined}>
    {loading ? <LoadingState>正在读取技术指标…</LoadingState> : quote ? (
      <FactGrid facts={[
        { label: "20 日相对强弱 RSI", value: <MetricHistoryButton subject={priceHistory} metric={{ key: "rsi", label: "20 日相对强弱 RSI", unit: "number" }}>{formatMarketNumber(analytics?.rsi_20 ?? null)}</MetricHistoryButton> },
        ...Object.entries(trend?.moving_averages ?? {}).map(([period, value]) => ({
          label: `${period} 日均线 MA`, value: <MetricHistoryButton subject={history} metric={{ key: `ma${period}`, label: `${period} 日均线`, unit: "number" }}>{fund && value != null ? perUnit.format(value) : formatMarketNumber(value)}</MetricHistoryButton>,
        })),
        ...Object.entries(trend?.slopes ?? {}).map(([period, value]) => ({
          label: `${period} 日趋势斜率`, value: <MetricHistoryButton subject={history} metric={{ key: `slope${period}`, label: `${period} 日趋势斜率`, unit: "percent" }}>{formatMarketPercent(value)}</MetricHistoryButton>,
        })),
        { label: "趋势加速度 ACC", value: <MetricHistoryButton subject={history} metric={{ key: "acceleration", label: "趋势加速度", unit: "points" }}>{trend?.acceleration == null ? "—" : formatMarketNumber(trend.acceleration * 100, true)}</MetricHistoryButton> },
      ]} />
    ) : <EmptyState title="暂无可计算的日线数据" />}
  </DataCard>;
}

export function TrendQualityCard({ quote, loading = false, history }: { quote?: TrendQuote; loading?: boolean; history?: HistoryDataset | HistorySubject }) {
  const trend = quote?.trend;
  const periods = Object.keys(trend?.slopes ?? {}).map(Number);
  return <DataCard title="趋势质量" subtitle={quote ? `${quote.trade_date} 收盘 · 当前行情口径` : undefined}>
    {loading ? <LoadingState>正在读取趋势质量…</LoadingState> : trend && periods.length ? (
      <>
        <DataTable aria-label="各周期趋势质量" rows={periods}
          columns={[
            { label: "周期", value: r => Number(r) },
            { label: "斜率（%／日）", value: r => trend.slopes[r], className: "text-right" },
            { label: "拟合优度 R²", value: r => trend.regression_r2?.[r], className: "text-right" },
            { label: "效率比 ER", value: r => trend.efficiency_ratio?.[r], className: "text-right" },
          ]}>
          {(shown) => shown.map((period) => {
              const r2 = trend.regression_r2?.[period];
              const er = trend.efficiency_ratio?.[period];
              const slope = trend.slopes[period];
              return <TableRow key={period}>
                <TableHead scope="row">{period} 日</TableHead>
                <TableCell className="text-right tabular-nums"><MetricHistoryButton subject={history} metric={{ key: `slope${period}`, label: `${period} 日趋势斜率`, unit: "percent" }}>{slope == null ? "—" : formatTrendSlope(slope)}</MetricHistoryButton></TableCell>
                <TableCell className="text-right tabular-nums">
                  <MetricHistoryButton subject={history} metric={{ key: `fit${period}`, label: `${period} 日拟合优度 R²`, unit: "number" }}>{r2 == null ? "—" : formatTrendQuality(r2)}</MetricHistoryButton>
                  {r2 == null ? null : <span className="ml-2 text-xs text-muted-foreground">{describeRegressionFit(r2)}</span>}
                </TableCell>
                <TableCell className="text-right tabular-nums"><MetricHistoryButton subject={history} metric={{ key: `efficiency${period}`, label: `${period} 日效率比 ER`, unit: "number" }}>{er == null ? "—" : formatTrendQuality(er)}</MetricHistoryButton></TableCell>
              </TableRow>;
            })}
        </DataTable>
        <p className="mt-3 text-xs leading-relaxed text-muted-foreground">
          方向看斜率。R² 描述对数收盘价的线性程度，分级仅供研究参考。ER 越接近 1，价格路径越少折返。
          样本不足或窗口内收盘价完全不变时，相关值留空。
        </p>
        {periods.includes(2) ? <p className="mt-1 text-xs text-muted-foreground">两个不同价格总能拟合成直线，2 日 R² 仅反映这一数学性质。</p> : null}
      </>
    ) : <EmptyState title="暂无可计算的日线数据" />}
  </DataCard>;
}

export function InstrumentFactorPanel({ target, quote, analytics, loading }: {
  target: MarketInstrumentTarget; quote?: MarketQuote; analytics?: Analytics | null; loading: boolean;
}) {
  const { client, cacheScope = "anonymous" } = useDataPlatformClient();
  return <section className="grid gap-4" aria-label="标的因子">
    <MarketPriceFactorCards quote={quote} analytics={analytics} loading={loading} history={indicatorSubject(target, "price", quote?.trade_date)} />
    {target.kind === "stock" && client ? <MarketSavedFactors
      key={target.symbol} client={client} cacheScope={cacheScope} symbol={target.symbol} /> : null}
  </section>;
}

export function MarketPriceFactorCards({ quote, analytics, loading = false, history }: {
  quote?: TrendQuote; analytics?: Analytics | null; loading?: boolean; history?: HistorySubject | HistoryDataset;
}) {
  const windows = ([5, 20, 60] as const).map(days => ({
    days, value: analytics?.[`momentum_${days}`] ?? null,
    metric: { key: `momentum${days}`, label: `${days} 日价格动量`, unit: "percent" } satisfies HistoryMetric,
  }));
  const limit = Math.max(...windows.map(({ value }) => value != null && Number.isFinite(value) ? Math.abs(value) : 0));
  const risk = (metric: HistoryMetric, value: number | null) => <div className="flex flex-wrap items-center justify-between gap-x-2 text-sm">
    <span className="text-xs text-muted-foreground">{metric.label}</span>
    <MetricHistoryButton subject={history} metric={metric}>
      {value == null ? "—" : rate.format(value)}
    </MetricHistoryButton>
  </div>;
  return <DataCard title="价格动量与风险" subtitle={quote ? `${quote.trade_date} · 当前行情口径` : undefined}>
    {loading ? <LoadingState>正在读取价格因子…</LoadingState> : analytics ? (
      <ContentLayout spacing="compact">
        <InlineGroup justify="between">
          <span className="text-xs text-muted-foreground">以零为中线，左右分别表示负动量和正动量。各周期共用刻度。</span>
          {history && <MetricChartButton title="多周期价格动量" initial={windows.map(({ metric }) => ({ subject: history, metric }))}>
            对比动量历史
          </MetricChartButton>}
        </InlineGroup>
        <div className="grid divide-y md:grid-cols-3 md:divide-x md:divide-y-0">
          {windows.map(({ days, metric, value }) => (
            <section key={days} aria-label={metric.label} className="grid min-w-0 content-start gap-2 py-3 md:px-4 md:first:pl-0 md:last:pr-0">
              <InlineGroup justify="between">
                <h4 className="text-sm font-medium">{days} 日动量</h4>
                <MetricHistoryButton subject={history} metric={metric} className="px-0">
                  <DivergingValue value={value} limit={limit} percent />
                </MetricHistoryButton>
              </InlineGroup>
              {days === 20 && risk({ key: "volatility", label: "20 日年化波动率", unit: "percent" }, analytics.volatility_20)}
              {days === 60 && risk({ key: "maximumDrawdown", label: "60 日最大回撤", unit: "percent", chart: "area" }, analytics.maximum_drawdown_60)}
            </section>
          ))}
        </div>
        <p className="text-xs text-muted-foreground">波动率按 252 个交易日年化，最大回撤为窗口内的损失幅度。— 表示缺少可计算的观测。</p>
      </ContentLayout>
    ) : <EmptyState title="暂无可计算的日线数据" />}
  </DataCard>;
}
