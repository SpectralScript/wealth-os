"use client";

import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import { useId, useMemo, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { TableCell, TableHead, TableRow } from "@/components/ui/table";
import { DataTable } from "@/components/ui/data-table";
import { useSession } from "@/features/auth/session-context";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import {
  formatMarketNumber, formatMarketPercent, readInstrumentMarketDetail, readMarketConstituents,
  type MarketDetailSection, type MarketKind,
} from "./market-monitor-client";
import {
  canReadEquityQuote, ConstituentMetricCell, ConstituentSnapshotStatus, useConstituentColumns, useConstituentSnapshot,
} from "./market-constituent-columns";
import { MarketSavedFactors } from "./market-saved-factors";
import { describeRegressionFit, formatTrendQuality, formatTrendSlope } from "./market-trend-presentation";
import { stockBoardLabel, stockListingLabel, type StockListingBoard } from "./stock-listing";

type Detail = OpenApiSchemas["InstrumentMarketDetailRead"];
type Field = OpenApiSchemas["InstrumentMarketFieldRead"];
type Analytics = OpenApiSchemas["MarketPriceAnalyticsRead"];
export type MarketQuote = OpenApiSchemas["MarketMonitorBar"] | OpenApiSchemas["EqualWeightPointRead"];
type TrendQuote = Pick<MarketQuote, "trade_date" | "trend">;
export type MarketInstrumentTarget = { kind: MarketKind | "equal-weight"; symbol: string; name: string; listing_board?: StockListingBoard | null };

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
    retry: false,
  });
}

type Fact = { label: string; value: ReactNode };

export function MarketFactGrid({ facts }: { facts: readonly Fact[] }) {
  return <dl className="grid grid-cols-2 gap-x-5 gap-y-4 sm:grid-cols-3">
    {facts.map(({ label, value }) => <div key={label} className="min-w-0">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-1 break-words text-sm font-semibold tabular-nums">{value}</dd>
    </div>)}
  </dl>;
}

function DetailFields({ fields = [], listingBoard }: { fields?: Field[]; listingBoard?: StockListingBoard | null }) {
  const board = stockBoardLabel(listingBoard);
  const facts = fields.map(field => ({
    label: fieldLabels[field.code] ?? field.code, value: (field.code === "market" ? board : undefined) ?? fieldValue(field),
  }));
  if (board && !fields.some(field => field.code === "market")) facts.push({ label: fieldLabels.market, value: board });
  return <MarketFactGrid facts={facts} />;
}

function DataCard({ title, subtitle, children }: { title: string; subtitle?: string; children: ReactNode }) {
  return <Card className="shadow-none">
    <CardHeader className="gap-1 px-4 py-4">
      <CardTitle asChild className="text-base"><h3>{title}</h3></CardTitle>
      {subtitle ? <p className="text-xs text-muted-foreground">{subtitle}</p> : null}
    </CardHeader>
    <CardContent className="px-4 pb-4 pt-0 sm:px-4 sm:pb-4">{children}</CardContent>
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
    {data?.status === "ok" ? (children ? children(data) : <DetailFields fields={data.fields} listingBoard={data.listing_board} />) : null}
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

export function InstrumentConstituentsPanel({ target, tradeDate, view, onChange, onOpen }: {
  target: MarketInstrumentTarget;
  tradeDate?: string;
  view: ConstituentView;
  onChange: (view: ConstituentView) => void;
  onOpen: (target: MarketInstrumentTarget) => void;
}) {
  const { accessToken, user } = useSession();
  const equal = target.kind === "equal-weight";
  const day = equal ? tradeDate : undefined;
  const query = useQuery({
    queryKey: ["market-constituents", user?.id, target.symbol, day],
    queryFn: ({ signal }) => readMarketConstituents(accessToken!, target.symbol, day, signal),
    enabled: Boolean(accessToken) && (!equal || Boolean(day)),
    staleTime: 5 * 60_000,
    retry: false,
  });
  if (equal && !day) return <DataCard title="成分名单">
    <EmptyState title="暂无已确认的等权样本">成分与对应收盘日的有效样本一致。</EmptyState>
  </DataCard>;
  return <DetailCard title="成分名单" query={query} dateLabel={equal ? "样本交易日" : "成分快照日"}
    unsupportedTitle={target.symbol.endsWith(".WI") ? "当前数据源未提供万得成分名单" : undefined}>
    {(data) => <Constituents data={data} view={view} onChange={onChange} onOpen={onOpen} />}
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
  const members = useMemo(() => data.constituents ?? [], [data.constituents]);
  const keyword = view.keyword.trim().toUpperCase();
  const matching = members.filter((member) => member.symbol.includes(keyword) || member.name?.toUpperCase().includes(keyword));
  const hasWeight = data.constituent_basis !== "industry_membership" && members.some((member) => member.weight != null);
  const columns = useConstituentColumns("index", hasWeight ?
    data.constituent_basis === "equal_weight_sample" ? "等权系数" : "权重" : undefined);
  const symbols = useMemo(() => [...new Set(members.map(member => member.symbol).filter(canReadEquityQuote))].sort(), [members]);
  const sampleDay = data.constituent_basis === "equal_weight_sample" ? data.observation_date ?? undefined : undefined;
  const quotes = useConstituentSnapshot(symbols, columns.include, sampleDay,
    data.constituent_basis !== "equal_weight_sample" || Boolean(sampleDay));
  const quoteDate = quotes.data?.trade_date;
  const value = (member: (typeof members)[number], id: (typeof columns.metrics)[number]["id"]) =>
    id === "weight" ? member.weight : quotes.data?.items?.[member.symbol]?.[id];
  const missingNames = members.filter((member) => !member.name).length;
  return <div className="grid min-w-0 gap-3">
    <div className="flex flex-wrap items-center justify-between gap-2">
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
    </div>
    {columns.include ? <ConstituentSnapshotStatus data={quotes.data} fetching={quotes.isFetching} failed={quotes.isError}
      retry={() => void quotes.refetch()} dateLabel={quoteDate !== sampleDay || !sampleDay} /> : null}
    {data.constituent_basis === "equal_weight_sample" ? <p className="text-xs text-muted-foreground">
      样本等权系数为 1／当日有效样本数。
    </p> : null}
    {matching.length ? <DataTable aria-label="成分股名单" containerClassName="max-h-[min(45dvh,26rem)]" headerClassName="sticky top-0 z-10 bg-muted" rows={matching} pageSize={constituentPageSize} controlledPageSize={view.pageSize}
      pageIndex={view.page} onPageChange={page => onChange({ ...view, page })} onPageSizeChange={pageSize => onChange({ ...view, pageSize, page: 0 })}
      columns={[
        { id: "symbol", label: "股票代码", value: r => r.symbol, className: "w-28 min-w-28 whitespace-nowrap bg-muted sm:sticky sm:left-0 sm:z-[1]" },
        { id: "name", label: "股票名称", value: r => r.name, className: "sticky left-0 z-[1] min-w-28 border-r bg-muted sm:left-28" },
        ...columns.metrics.map(metric => ({
          id: metric.id, label: metric.label, value: (row: (typeof members)[number]) => value(row, metric.id),
          firstDirection: "descending" as const, className: "whitespace-nowrap text-right",
        })),
      ]}>
      {shown => shown.map(item => <TableRow key={item.symbol}>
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
        </TableCell>
        {columns.metrics.map(metric => <ConstituentMetricCell key={metric.id} value={value(item, metric.id)} format={metric.format} />)}
      </TableRow>)}
    </DataTable> : <EmptyState title="没有匹配的成分股"
      action={<Button variant="outline" size="sm" onClick={() => onChange({ ...view, keyword: "", page: 0 })}>清除筛选</Button>} />}
  </div>;
}

function NavHistory({ data }: { data: Detail }) {
  const history = data.nav_history ?? [];
  return <div className="grid gap-4">
    <DetailFields fields={data.fields} />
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
  </div>;
}

export function InstrumentProfilePanel({ target, profile, quote, startDate }: {
  target: MarketInstrumentTarget;
  profile: DetailQuery;
  quote?: MarketQuote;
  startDate?: string;
}) {
  const reports = useInstrumentMarketDetail(target, "reports", target.kind !== "index");
  if (target.kind === "equal-weight") {
    const equal = quote && "constituents" in quote ? quote : undefined;
    return <DataCard title="编制口径" subtitle="WealthQuant · TuShare">
      <MarketFactGrid facts={[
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
  return <section className="grid items-start gap-4 lg:grid-cols-[minmax(0,4fr)_minmax(0,5fr)]" aria-label="标的资料">
    <DetailCard title="基本资料" query={profile} />
    <DetailCard title={title} query={reports} dateLabel={target.kind === "stock" ? "报告期" : "净值日"}>
      {(data) => target.kind === "fund" ? <NavHistory data={data} /> : <DetailFields fields={data.fields} />}
    </DetailCard>
  </section>;
}

export function InstrumentMetricsPanel({ target, quote, analytics, loading }: {
  target: MarketInstrumentTarget; quote?: MarketQuote; analytics?: Analytics | null; loading: boolean;
}) {
  const metrics = useInstrumentMarketDetail(target, target.kind === "fund" ? "reports" : "metrics");
  return <section className="grid items-start gap-4 lg:grid-cols-2" aria-label="标的指标">
    <MarketTechnicalCard quote={quote} analytics={analytics} loading={loading} fund={target.kind === "fund"} />
    {target.kind !== "equal-weight" ? <DetailCard
      title={target.kind === "fund" ? "净值指标" : "估值与交易指标"} query={metrics}
      dateLabel={target.kind === "fund" ? "净值日" : "交易日"} /> : null}
    <div className="lg:col-span-2"><TrendQualityCard quote={quote} loading={loading} /></div>
  </section>;
}

export function MarketTechnicalCard({ quote, analytics, loading = false, fund = false }: {
  quote?: TrendQuote; analytics?: Analytics | null; loading?: boolean; fund?: boolean;
}) {
  const trend = quote?.trend;
  return <DataCard title="技术指标" subtitle={quote ? `${quote.trade_date} 收盘 · 当前行情口径` : undefined}>
    {loading ? <LoadingState>正在读取技术指标…</LoadingState> : quote ? (
      <MarketFactGrid facts={[
        { label: "RSI20", value: formatMarketNumber(analytics?.rsi_20 ?? null) },
        ...Object.entries(trend?.moving_averages ?? {}).map(([period, value]) => ({
          label: `MA${period}`, value: fund && value != null ? perUnit.format(value) : formatMarketNumber(value),
        })),
        ...Object.entries(trend?.slopes ?? {}).map(([period, value]) => ({
          label: `Slope${period}／日`, value: formatMarketPercent(value),
        })),
        { label: "ACC（百分点）", value: trend?.acceleration == null ? "—" : formatMarketNumber(trend.acceleration * 100, true) },
      ]} />
    ) : <EmptyState title="暂无可计算的日线数据" />}
  </DataCard>;
}

export function TrendQualityCard({ quote, loading = false }: { quote?: TrendQuote; loading?: boolean }) {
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
                <TableCell className="text-right tabular-nums">{slope == null ? "—" : formatTrendSlope(slope)}</TableCell>
                <TableCell className="text-right tabular-nums">
                  {r2 == null ? "—" : formatTrendQuality(r2)}
                  {r2 == null ? null : <span className="ml-2 text-xs text-muted-foreground">{describeRegressionFit(r2)}</span>}
                </TableCell>
                <TableCell className="text-right tabular-nums">{er == null ? "—" : formatTrendQuality(er)}</TableCell>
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
    <MarketPriceFactorCards quote={quote} analytics={analytics} loading={loading} />
    {target.kind === "stock" && client ? <MarketSavedFactors
      key={target.symbol} client={client} cacheScope={cacheScope} symbol={target.symbol} /> : null}
  </section>;
}

export function MarketPriceFactorCards({ quote, analytics, loading = false }: {
  quote?: TrendQuote; analytics?: Analytics | null; loading?: boolean;
}) {
  return <div className="grid items-start gap-4 lg:grid-cols-2">
    <DataCard title="价格动量" subtitle={quote ? `${quote.trade_date} 收盘 · 当前行情口径` : undefined}>
      {loading ? <LoadingState>正在读取价格因子…</LoadingState> : analytics ? (
        <MarketFactGrid facts={[
          { label: "5 日", value: formatMarketPercent(analytics.momentum_5) },
          { label: "20 日", value: formatMarketPercent(analytics.momentum_20) },
          { label: "60 日", value: formatMarketPercent(analytics.momentum_60) },
        ]} />
      ) : <EmptyState title="暂无可计算的日线数据" />}
    </DataCard>
    <DataCard title="风险因子" subtitle="波动率按 252 个交易日年化；最大回撤为窗口内的损失幅度。">
      {loading ? <LoadingState>正在读取风险因子…</LoadingState> : analytics ? (
        <MarketFactGrid facts={[
          { label: "20 日年化波动率", value: analytics.volatility_20 == null ? "—" : rate.format(analytics.volatility_20) },
          { label: "60 日最大回撤", value: analytics.maximum_drawdown_60 == null ? "—" : rate.format(analytics.maximum_drawdown_60) },
        ]} />
      ) : <EmptyState title="暂无可计算的日线数据" />}
    </DataCard>
  </div>;
}
