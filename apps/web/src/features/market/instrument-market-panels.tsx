"use client";

import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useSession } from "@/features/auth/session-context";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import {
  formatMarketNumber, formatMarketPercent, readInstrumentMarketDetail, type MarketDetailSection, type MarketKind,
} from "./market-monitor-client";
import { MarketSavedFactors } from "./market-saved-factors";
import { describeRegressionFit, formatTrendQuality, formatTrendSlope } from "./market-trend-presentation";

type Detail = OpenApiSchemas["InstrumentMarketDetailRead"];
type Field = OpenApiSchemas["InstrumentMarketFieldRead"];
type Analytics = OpenApiSchemas["MarketPriceAnalyticsRead"];
export type MarketQuote = OpenApiSchemas["MarketMonitorBar"] | OpenApiSchemas["EqualWeightPointRead"];
export type MarketInstrumentTarget = { kind: MarketKind | "equal-weight"; symbol: string; name: string };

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

function DetailFields({ fields = [] }: { fields?: Field[] }) {
  return <MarketFactGrid facts={fields.map((field) => ({
    label: fieldLabels[field.code] ?? field.code, value: fieldValue(field),
  }))} />;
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

function DetailCard({ title, query, dateLabel = "数据日期", children }: {
  title: string; query: DetailQuery; dateLabel?: string; children?: (data: Detail) => ReactNode;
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
    {data?.status === "ok" ? (children ? children(data) : <DetailFields fields={data.fields} />) : null}
    {data && data.status !== "ok" ? (
      <EmptyState title={noData[data.status]}
        action={data.status === "unavailable" ? (
          <Button variant="outline" size="sm" onClick={() => void query.refetch()}>重试</Button>
        ) : undefined}
        actionItems={data.status === "unconfigured" || data.status === "permission" ? [
          { href: "/data/sources", label: "查看数据源" },
        ] : undefined} />
    ) : null}
  </DataCard>;
}

function Constituents({ data, onOpen }: { data: Detail; onOpen: (target: MarketInstrumentTarget) => void }) {
  const members = data.constituents ?? [];
  return <>
    <p className="mb-2 text-sm text-muted-foreground">权重前 {members.length} 名 · 共 {data.constituent_count} 只</p>
    <Table aria-label="指数主要成分与权重">
      <TableHeader><TableRow>
        <TableHead className="w-12">排名</TableHead><TableHead>成分代码</TableHead><TableHead className="text-right">权重</TableHead>
      </TableRow></TableHeader>
      <TableBody>{members.map((item, index) => <TableRow key={item.symbol}>
        <TableCell className="tabular-nums text-muted-foreground">{index + 1}</TableCell>
        <TableCell>
          {/^[0-9]{6}\.(SH|SZ|BJ)$/.test(item.symbol) ? (
            <Button variant="link" className="h-auto p-0 tabular-nums" size="sm"
              onClick={() => onOpen({ kind: "stock", name: item.symbol, symbol: item.symbol })}>{item.symbol}</Button>
          ) : item.symbol}
        </TableCell>
        <TableCell className="text-right tabular-nums">{rate.format(item.weight)}</TableCell>
      </TableRow>)}</TableBody>
    </Table>
  </>;
}

function NavHistory({ data }: { data: Detail }) {
  const history = data.nav_history ?? [];
  return <div className="grid gap-4">
    <DetailFields fields={data.fields} />
    {history.length ? (
      <Table aria-label="最近单位净值">
        <TableHeader><TableRow>
          <TableHead>净值日期</TableHead><TableHead>公告日期</TableHead><TableHead className="text-right">单位净值（元）</TableHead>
        </TableRow></TableHeader>
        <TableBody>{history.map((row) => <TableRow key={row.observation_date}>
          <TableCell>{row.observation_date}</TableCell><TableCell>{row.published_date}</TableCell>
          <TableCell className="text-right tabular-nums">{perUnit.format(row.unit_nav)}</TableCell>
        </TableRow>)}</TableBody>
      </Table>
    ) : null}
  </div>;
}

export function InstrumentProfilePanel({ target, profile, quote, startDate, onOpen }: {
  target: MarketInstrumentTarget;
  profile: DetailQuery;
  quote?: MarketQuote;
  startDate?: string;
  onOpen: (target: MarketInstrumentTarget) => void;
}) {
  const reports = useInstrumentMarketDetail(target, "reports");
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
  const title = target.kind === "stock" ? "最新财务指标" : target.kind === "index" ? "成分与权重" : "净值记录";
  return <section className="grid items-start gap-4 lg:grid-cols-[minmax(0,4fr)_minmax(0,5fr)]" aria-label="标的资料">
    <DetailCard title="基本资料" query={profile} />
    <DetailCard title={title} query={reports} dateLabel={target.kind === "stock" ? "报告期" : target.kind === "fund" ? "净值日" : "成分快照日"}>
      {(data) => target.kind === "index" ? <Constituents data={data} onOpen={onOpen} /> :
        target.kind === "fund" ? <NavHistory data={data} /> : <DetailFields fields={data.fields} />}
    </DetailCard>
  </section>;
}

export function InstrumentMetricsPanel({ target, quote, analytics, loading }: {
  target: MarketInstrumentTarget; quote?: MarketQuote; analytics?: Analytics | null; loading: boolean;
}) {
  const metrics = useInstrumentMarketDetail(target, target.kind === "fund" ? "reports" : "metrics");
  const trend = quote?.trend;
  return <section className="grid items-start gap-4 lg:grid-cols-2" aria-label="标的指标">
    <DataCard title="技术指标" subtitle={quote ? `${quote.trade_date} 收盘 · 当前行情口径` : undefined}>
      {loading ? <LoadingState>正在读取技术指标…</LoadingState> : quote ? (
        <MarketFactGrid facts={[
          { label: "RSI20", value: formatMarketNumber(analytics?.rsi_20 ?? null) },
          ...Object.entries(trend?.moving_averages ?? {}).map(([period, value]) => ({
            label: `MA${period}`, value: target.kind === "fund" && value != null ? perUnit.format(value) : formatMarketNumber(value),
          })),
          ...Object.entries(trend?.slopes ?? {}).map(([period, value]) => ({
            label: `Slope${period}／日`, value: formatMarketPercent(value),
          })),
          { label: "ACC（百分点）", value: trend?.acceleration == null ? "—" : formatMarketNumber(trend.acceleration * 100, true) },
        ]} />
      ) : <EmptyState title="暂无可计算的日线数据" />}
    </DataCard>
    {target.kind !== "equal-weight" ? <DetailCard
      title={target.kind === "fund" ? "净值指标" : "估值与交易指标"} query={metrics}
      dateLabel={target.kind === "fund" ? "净值日" : "交易日"} /> : null}
    <TrendQualityCard quote={quote} loading={loading} />
  </section>;
}

function TrendQualityCard({ quote, loading }: { quote?: MarketQuote; loading: boolean }) {
  const trend = quote?.trend;
  const periods = Object.keys(trend?.slopes ?? {}).map(Number);
  return <div className="lg:col-span-2">
    <DataCard title="趋势质量" subtitle={quote ? `${quote.trade_date} 收盘 · 当前行情口径` : undefined}>
      {loading ? <LoadingState>正在读取趋势质量…</LoadingState> : trend && periods.length ? (
        <>
          <Table aria-label="各周期趋势质量">
            <TableHeader><TableRow>
              <TableHead scope="col">周期</TableHead>
              <TableHead scope="col" className="text-right">斜率（%／日）</TableHead>
              <TableHead scope="col" className="text-right">拟合优度 R²</TableHead>
              <TableHead scope="col" className="text-right">效率比 ER</TableHead>
            </TableRow></TableHeader>
            <TableBody>{periods.map((period) => {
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
            })}</TableBody>
          </Table>
          <p className="mt-3 text-xs leading-relaxed text-muted-foreground">
            方向看斜率。R² 描述对数收盘价的线性程度，分级仅供研究参考。ER 越接近 1，价格路径越少折返。
            样本不足或窗口内收盘价完全不变时，相关值留空。
          </p>
          {periods.includes(2) ? <p className="mt-1 text-xs text-muted-foreground">两个不同价格总能拟合成直线，2 日 R² 仅反映这一数学性质。</p> : null}
        </>
      ) : <EmptyState title="暂无可计算的日线数据" />}
    </DataCard>
  </div>;
}

export function InstrumentFactorPanel({ target, quote, analytics, loading }: {
  target: MarketInstrumentTarget; quote?: MarketQuote; analytics?: Analytics | null; loading: boolean;
}) {
  const { client, cacheScope = "anonymous" } = useDataPlatformClient();
  return <section className="grid gap-4" aria-label="标的因子">
    <div className="grid items-start gap-4 lg:grid-cols-2">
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
    </div>
    {target.kind === "stock" && client ? <MarketSavedFactors
      key={target.symbol} client={client} cacheScope={cacheScope} symbol={target.symbol} /> : null}
  </section>;
}
