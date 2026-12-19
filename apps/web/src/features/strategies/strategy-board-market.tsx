"use client";

import { ActionLink } from "@/components/layout/action-link";
import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { InlineGroup } from "@/components/layout/inline-group";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DataTable } from "@/components/ui/data-table";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { TableCell, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { readMarketEnvironment, readMarketSentiment, readMarketStructure } from "@/features/market/market-monitor-client";
import { MarketSentimentPanel } from "@/features/market/market-sentiment-panel";
import { marketV5Label, scopedRegimeLabel } from "@/features/market/market-mechanisms";
import type { StrategyResearchRoute } from "@/lib/api/strategy-versions";
import type { StrategyWatchCode } from "@/lib/api/strategy-watch";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { formatPoints, formatSignedPercent, StrategyBoardComparison } from "./strategy-board-comparison";
import { MetricHistoryButton, type HistoryMetric, type HistorySubject } from "@/features/metrics/metric-history";

type Regime = NonNullable<OpenApiSchemas["MarketEnvironmentRead"]["regime_v5"]>;
type Metric = [HistoryMetric, number | null | undefined, HistorySubject["scope"]?];
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });

export function formatBoardValue(value: number | null | undefined, unit: "percent" | "number" = "number") {
  return value == null ? "—" : (unit === "percent" ? percent : number).format(value);
}

function marketMetrics(code: StrategyWatchCode, regime: Regime): Metric[] {
  const { measurements: m, rotation: r } = regime;
  const breadth: Metric = [{ key: "breadth20", label: "高于 20 日均线比例", unit: "percent" }, m.breadth[20]?.ratio];
  const retention: Metric = [{ key: "retention", label: "强势行业留存", unit: "percent" }, r.top_k_retention, "rotation"];
  const trend: Metric = [{ key: "trend20", label: "市场 20 日趋势折算日变化", unit: "percent" }, m.trend_rate20];
  const dispersion: Metric = [{ key: "dispersion", label: "行业收益离散度", unit: "percent" }, r.dispersion20, "rotation"];
  if (code.startsWith("B")) return [retention, dispersion,
    [{ key: "rankCorrelation", label: "行业排名相关", unit: "number" }, r.rank_spearman, "rotation"],
    [{ key: "positive", label: "上涨行业占比", unit: "percent" }, r.positive_ratio, "rotation"]];
  if (code.startsWith("C")) return [breadth, retention, trend,
    [{ key: "r2", label: "市场趋势拟合度", unit: "number" }, m.r2_20]];
  if (code.startsWith("D")) return [
    [{ key: "drawdown", label: "60 日市场回撤", unit: "percent" }, m.drawdown60],
    [{ key: "drawdownPercentile", label: "回撤历史分位", unit: "percent" }, m.drawdown_percentile],
    breadth, [{ key: "newLow", label: "创新低比例", unit: "percent" }, m.new_low_ratio20],
    [{ key: "trend60", label: "市场 60 日趋势折算日变化", unit: "percent" }, m.trend_rate60],
    ...(code === "D1" ? [trend] : []),
    [{ key: "limitDown", label: "跌停比例", unit: "percent" }, m.limit_down_ratio],
    [{ key: "volatilityPercentile", label: "市场波动历史分位", unit: "percent" }, m.volatility_percentile],
    [{ key: "volumeBalance", label: "上涨／下跌成交量", unit: "number" }, m.up_down_volume_ratio],
    [{ key: "advance", label: "当日上涨股票比例", unit: "percent" }, m.advance_ratio],
  ];
  if (code.startsWith("E")) return [trend, dispersion,
    [{ key: "volatilityPercentile", label: "波动历史分位", unit: "percent" }, m.volatility_percentile],
    [{ key: "limitDown", label: "跌停比例", unit: "percent" }, m.limit_down_ratio]];
  return [trend, breadth, dispersion, [{ key: "overnight", label: "市场隔夜收益", unit: "percent" }, m.benchmark_overnight_return]];
}

function BoardMetrics({ metrics }: { metrics: Metric[] }) {
  return <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4">
    {metrics.map(([metric, value, scope = "market"]) => <div key={metric.key}>
      <dt className="text-sm text-muted-foreground">{metric.label}</dt>
      <dd className="mt-1 font-medium tabular-nums">
        <MetricHistoryButton className="-ml-1" subject={{ scope, symbol: "all", name: "A 股市场" }} metric={metric}>
          {formatBoardValue(value, metric.unit === "percent" ? "percent" : "number")}
        </MetricHistoryButton>
      </dd>
    </div>)}
  </dl>;
}

export function StrategyBoardMarket({ code, token, owner, route }: {
  code: StrategyWatchCode; token: string; owner: string; route?: StrategyResearchRoute;
}) {
  const sentimentBoard = code.startsWith("F");
  const environment = useQuery({
    queryKey: ["strategy-board-market", owner, "environment"],
    queryFn: ({ signal }) => readMarketEnvironment(token, signal),
    staleTime: 60_000,
  });
  const sentiment = useQuery({
    queryKey: ["strategy-board-market", owner, "sentiment"],
    queryFn: ({ signal }) => readMarketSentiment(token, signal),
    enabled: sentimentBoard,
    staleTime: 60_000,
  });
  const regime = environment.data?.regime_v5;
  const rankings = code.startsWith("B") || code.startsWith("C") || code === "D2";
  return <Card>
    <CardHeader>
      <InlineGroup justify="between">
        <CardTitle asChild><h2>市场与策略条件</h2></CardTitle>
        <Button asChild variant="outline" size="sm"><Link href="/quant/routing">查看策略路由</Link></Button>
      </InlineGroup>
      <CardDescription>{sentimentBoard ? "市场情绪及昨日活跃股反馈" : "最近可用的收盘市场状态"}</CardDescription>
    </CardHeader>
    <CardContent layout="stack">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Badge variant="outline">{marketV5Label(route?.market ?? regime?.market)}</Badge>
        {route?.mode === "cash" ? <Badge variant="secondary">现金观察</Badge> : null}
        {environment.data?.trade_date ? <span className="text-muted-foreground">市场收盘 {environment.data.trade_date}</span> : null}
      </div>
      {sentimentBoard ? (
        <MarketSentimentPanel data={sentiment.data} pending={sentiment.isPending} error={sentiment.isError}
          retry={() => void sentiment.refetch()}
          renderMetric={(sample, metric, value, comparison) => <MetricHistoryButton
            subject={{ scope: "sentiment", symbol: sample, name: sample === "all" ? "全 A 有效样本" : sample === "st" ? "风险警示股" : `${sample}% 限幅样本` }}
            metric={metric} comparison={comparison}>{value}</MetricHistoryButton>} />
      ) : (
        environment.isPending ? <LoadingState>正在读取市场指标</LoadingState>
          : environment.isError ? <ApiErrorAlert error={environment.error} onRetry={() => void environment.refetch()} />
          : regime ? <>
            {code.startsWith("D") ? <div className="max-w-xl">
              <StrategyBoardComparison title="全市场抛压与广度 · 近 5 日变化" signed format={formatPoints}
                items={[{ key: "breadthChange5", label: "高于 20 日均线的股票占比", value: regime.measurements.breadth_change5 },
                  { key: "newLowChange5", label: "创 20 日新低的股票占比", value: regime.measurements.new_low_change5, tone: "context" as const }]
                  .map((item) => ({ ...item, history: (text) => <MetricHistoryButton
                    subject={{ scope: "market", symbol: "all", name: "A 股市场" }} metric={{ ...item, label: `${item.label}近 5 日变化`, unit: "points" }}>
                    {text}</MetricHistoryButton> }))}
                note="正值表示占比增加。广度上升、创新低比例下降时，可进一步核对价格是否同步修复。" />
            </div> : null}
            <BoardMetrics metrics={marketMetrics(code, regime)} />
          </>
          : <EmptyState title="暂无可用的收盘市场指标"><ActionLink href="/market/overview">查看行情与覆盖情况</ActionLink></EmptyState>
      )}
      {rankings ? <SectorObservations code={code} owner={owner} token={token}
        regime={regime} regimeDate={environment.data?.trade_date} /> : null}
    </CardContent>
  </Card>;
}

function SectorObservations({ code, token, owner, regime, regimeDate }: {
  code: StrategyWatchCode; token: string; owner: string; regime?: Regime | null; regimeDate?: string | null;
}) {
  const structure = useQuery({
    queryKey: ["strategy-board-market", owner, "structure"],
    queryFn: ({ signal }) => readMarketStructure(token, signal), staleTime: 60_000, retry: false,
  });
  const snapshot = structure.data;
  const sectors = snapshot?.industries.rows ?? [];
  const rows = sectors.map((row) => {
    const labels = row.trade_date === regimeDate ? regime?.sectors.find((sector) => sector.symbol === row.symbol)?.labels : undefined;
    return { ...row, labels: labels?.map((label) => scopedRegimeLabel(label, "industry")).join("、") || "—", repair: labels?.includes("M4") ?? false };
  });
  const metrics = [
    { key: "absolute20", label: "20 日绝对收益", value: (row: typeof rows[number]) => row.strengths[20]?.absolute_return },
    { key: "relative20", label: "20 日相对收益", value: (row: typeof rows[number]) => row.strengths[20]?.relative_return },
    { key: "relative60", label: "60 日相对收益", value: (row: typeof rows[number]) => row.strengths[60]?.relative_return },
    { key: "aboveMa20", label: "高于 20 日均线", value: (row: typeof rows[number]) => row.internals?.above_ma20 },
    { key: "breadthChange5", label: "广度 5 日变化", value: (row: typeof rows[number]) => row.internals?.above_ma20_change_5 },
    { key: "persistence", label: "强势留存比例", value: (row: typeof rows[number]) => row.persistence.ratio },
  ];
  const columns = [{ label: "行业", value: (row: typeof rows[number]) => row.name }, ...metrics,
    { label: "行业状态", value: (row: typeof rows[number]) => row.labels }];
  const repair = code === "D2";
  const rotation = code === "B1";
  const x = repair
    ? { ...metrics[4], format: formatPoints }
    : { ...metrics[1], format: formatSignedPercent };
  const y = rotation || repair
    ? { ...metrics[0], signed: true }
    : { ...metrics[3], label: "高于 20 日均线的成分占比", signed: false };
  const compared = rows.filter((row) => x.value(row) != null)
    .sort((a, b) => (x.value(b) ?? 0) - (x.value(a) ?? 0) || a.symbol.localeCompare(b.symbol)).slice(0, 6);
  const comparableReturnBound = rotation
    ? Math.max(0, ...compared.flatMap((row) => [Math.abs(x.value(row) ?? 0), Math.abs(y.value(row) ?? 0)]))
    : undefined;
  function sectorHistory(row: typeof rows[number], key: string, label: string, unit: "percent" | "points") {
    return function renderSectorHistory(text: string) {
      return <MetricHistoryButton
        subject={{ scope: key === "persistence" ? "rotation" : "sector", symbol: row.symbol, name: row.name }}
        metric={{ key, label, unit }}>{text}</MetricHistoryButton>;
    };
  }
  const styleItems = snapshot?.styles.map((row) => ({ label: row.name, value: row.windows[20]?.spread,
    history: (text: string) => <MetricHistoryButton subject={{ scope: "style", symbol: row.key, name: row.name }}
      metric={{ key: "spread20", label: "20 日风格收益差", unit: "percent" }}>{text}</MetricHistoryButton>,
  })) ?? [];
  return <section className="flex min-w-0 flex-col gap-2" aria-label="行业强度和广度">
    <h3 className="text-base font-semibold">行业强度和广度</h3>
    {structure.isPending ? <LoadingState>正在读取行业量价截面</LoadingState> : null}
    {structure.isError ? <ApiErrorAlert error={structure.error} onRetry={() => void structure.refetch()} /> : null}
    {snapshot && !rows.length ? <EmptyState title="暂无行业强度及广度数据" /> : null}
    {rows.length ? <>
      <p className="text-sm text-muted-foreground">{snapshot?.trade_date ?? "最近可用截面"} · 行业相对收益按行情页的市场基准计算。
        {snapshot?.status === "incomplete" ? " 部分行业覆盖不足。" : ""}</p>
      <Tabs defaultValue={compared.length ? "comparison" : "details"}>
        <TabsList aria-label="切换行业观察视图">
          <TabsTrigger value="comparison" disabled={!compared.length}>领先行业对照</TabsTrigger>
          <TabsTrigger value="details">全部行业明细</TabsTrigger>
        </TabsList>
        <TabsContent value="comparison" className="flex flex-col gap-3 data-[state=inactive]:hidden">
          <p className="text-xs text-muted-foreground">按{x.label}展示有数据的前 {compared.length} 个行业。
            {rotation ? " 对照绝对收益，识别相对抗跌但仍下跌的行业。"
              : repair ? " 对照绝对收益，观察广度回升是否出现在此前表现较弱的行业。"
              : " 对照成分参与情况，观察行业强势是否集中在少数股票。"}
          </p>
          <ContentLayout layout="pair">
            <StrategyBoardComparison title={x.label} signed format={x.format} maximum={comparableReturnBound}
              items={compared.map((row) => ({ label: row.name, value: x.value(row),
                history: sectorHistory(row, x.key, x.label, repair ? "points" : "percent") }))} />
            <StrategyBoardComparison title={y.label} signed={y.signed} maximum={y.signed ? comparableReturnBound : 1}
              format={y.signed ? formatSignedPercent : (value) => formatBoardValue(value, "percent")}
              items={compared.map((row) => ({ label: row.name, value: y.value(row), tone: "context",
                history: sectorHistory(row, y.key, y.label, "percent") }))} />
          </ContentLayout>
        </TabsContent>
        <TabsContent value="details">
          <DataTable aria-label="行业强度和广度" rows={repair ? [...rows].sort((a, b) => Number(b.repair) - Number(a.repair)) : rows}
            columns={columns} pageSize={8} initialSort={repair ? undefined : { column: 2, direction: "descending" }}>
            {(shown) => shown.map((row) => <TableRow key={row.symbol}>
              <TableCell>{row.name}</TableCell>
              {metrics.map(({ key, label, value }) => {
                const current = value(row);
                return <TableCell key={key} className="tabular-nums">
                  {sectorHistory(row, key, label, key === "breadthChange5" ? "points" : "percent")(
                    key === "breadthChange5" && current != null ? formatPoints(current) : formatBoardValue(current, "percent")
                  )}
                </TableCell>;
              })}
              <TableCell>{row.labels}</TableCell>
            </TableRow>)}
          </DataTable>
        </TabsContent>
      </Tabs>
    </> : null}
    {code === "B2" && styleItems.length ? <div className="max-w-xl">
      <StrategyBoardComparison title="风格对照 · 20 日收益差" items={styleItems} signed format={formatSignedPercent} />
    </div> : null}
  </section>;
}
