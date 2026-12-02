"use client";

import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import Link from "next/link";
import { useMemo, useState } from "react";

import { FactGrid } from "@/components/ui/fact-grid";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { FutuMarketDepthLayout } from "@/features/market/futu-market-depth";
import { FutuMarketSessionBadge, useFutuMinuteAvailability } from "@/features/market/futu-minute-chart";
import { InstrumentProfilePanel, marketAmount, useInstrumentMarketDetail, type MarketInstrumentTarget } from "@/features/market/instrument-market-panels";
import { defaultMarketAdjustment, MarketAdjustmentNotice, MarketChartAdjustmentControl } from "@/features/market/market-chart-adjustment";
import { readLocalMarketRegime, readMarketHistoryPage, type MarketPriceAdjustment } from "@/features/market/market-monitor-client";
import { MarketPriceChart } from "@/features/market/market-price-chart";
import { useMarketChartHistory } from "@/features/market/use-market-chart-history";
import { marketTrendQuery } from "@/features/market/market-trend-settings";
import { scopedRegimeLabel } from "@/features/market/market-mechanisms";
import type { StrategyWatchCode, StrategyWatchTarget } from "@/lib/api/strategy-watch";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { instrumentPath, isEtfBoard } from "./strategy-board-config";
import { formatSignedPercent, StrategyBoardComparison } from "./strategy-board-comparison";
import { MetricHistoryButton } from "@/features/metrics/metric-history";
import { readMetricHistoryPage, shiftHistoryDate } from "@/features/metrics/metric-history-query";
import { formatBoardValue } from "./strategy-board-market";
import { strategyPriceComparison, strategyPriceViews, strategyTrendSettings } from "./strategy-board-price-view";
import { StrategyBoardSpecialData } from "./strategy-board-special-data";
import type { BoardAccess } from "./strategy-board-watch";
import { detailMeasures, formatObservation, instrumentHistorySubject, observationStatus, residualStatus, strategyObservations } from "./strategy-observation-metrics";

type Quote = OpenApiSchemas["MarketEquitySnapshotRow"];
export function StrategyBoardInstrument({ access, code, target, quote, observationQuery }: {
  access: BoardAccess; code: StrategyWatchCode; target: StrategyWatchTarget; quote?: Quote;
  observationQuery: UseQueryResult<OpenApiSchemas["MarketObservationRead"]>;
}) {
  const fund = isEtfBoard(code);
  const live = Boolean(target.eligible && target.quote_symbol);
  const view = strategyPriceViews[code];
  const trends = useMemo(() => strategyTrendSettings(view), [view]);
  const kind = fund ? "fund" : "stock";
  const [tab, setTab] = useState("chart");
  const chartActive = live && tab === "chart";
  const [adjustment, setAdjustment] = useState<MarketPriceAdjustment>(() => defaultMarketAdjustment(kind));
  const selectedMarket: MarketInstrumentTarget = { kind, symbol: target.quote_symbol ?? "", name: target.name };
  const trendQuery = trends ? marketTrendQuery(trends) : undefined;
  const availability = useFutuMinuteAvailability(selectedMarket.symbol, kind, { enabled: chartActive });
  const [visibleThrough, setVisibleThrough] = useState<string>();
  const history = useMarketChartHistory({
    queryKey: ["strategy-board-instrument", access.owner, kind, selectedMarket.symbol, trendQuery, adjustment, chartActive],
    async fetchPage(before, signal, anchor) {
      const page = await readMarketHistoryPage(access.token, kind, selectedMarket.symbol, before, signal, trendQuery, "day", {
        adjustment, anchor, liveDay: chartActive,
      });
      if (before && ["delayed", "unavailable", "unconfigured"].includes(page.status)) throw new Error("历史行情暂不可用。");
      return page;
    },
    enabled: live, prefetch: chartActive, refreshHead: chartActive,
    visibleThrough, session: availability.data?.session,
  });
  const localStateBoard = code.startsWith("C") || code.startsWith("E");
  const local = useQuery({
    queryKey: ["strategy-board-local-state", access.owner, selectedMarket.symbol],
    queryFn: ({ signal }) => readLocalMarketRegime(access.token, selectedMarket.symbol, signal),
    enabled: live && localStateBoard, staleTime: 60_000, retry: false,
  });
  const showProfile = live && (fund || code.startsWith("A") || code === "E2");
  const profile = useInstrumentMarketDetail(selectedMarket, "profile", showProfile);
  const rows = history.rows;
  const latest = rows.at(-1);
  const intraday = history.head?.live_daily;
  const closeRows = intraday && intraday.method !== "futu_daily"
    ? rows.filter(({ trade_date }) => trade_date < intraday.trade_date) : rows;
  const current = observationQuery.data;
  const observation = current?.observation;
  const comparison = observation ? strategyPriceComparison(view, observation) : [];
  const priceHistory = instrumentHistorySubject(target, kind, "close");
  const chartPricing = { adjustment, adjustmentAnchor: history.head?.adjustment_anchor };
  const chartSubject = priceHistory ? { ...priceHistory, ...chartPricing } : undefined;
  const referenceDay = closeRows.at(-1)?.trade_date;
  const adjustedReference = useQuery({
    queryKey: ["strategy-board-adjusted-high", access.owner, chartSubject, referenceDay],
    queryFn: ({ signal }) => readMetricHistoryPage(access.token, chartSubject!, shiftHistoryDate(referenceDay!, 1), signal),
    enabled: Boolean(view.previousHigh && referenceDay && chartSubject?.adjustmentAnchor && adjustment !== "raw"),
    staleTime: 180_000, retry: false,
  });
  const referencePrice = adjustment === "raw"
    ? observation && referenceDay === observation.trade_date
      ? (view.previousHigh === 5 ? observation.prior_high5 : view.previousHigh === 20 ? observation.prior_high20 : null)
      : null
    : adjustedReference.data?.points?.find((point) => point.date === referenceDay)?.values[`high${view.previousHigh}`];
  const marketHref = `/market/instruments?kind=${fund ? "fund" : "stock"}&symbol=${encodeURIComponent(selectedMarket.symbol)}`;
  const brokerHref = `/decisions/external-facts?${new URLSearchParams({ market: target.market, symbol: target.symbol })}`;

  return <>
    {live && !fund ? <StrategyBoardSpecialData code={code} symbol={selectedMarket.symbol} name={target.name}
      tradeDate={observation?.trade_date} pricePending={observationQuery.isPending} token={access.token} owner={access.owner} /> : null}
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle asChild><h2>{target.name} · 跟踪指标</h2></CardTitle>
          <div className="flex flex-wrap gap-2">
            {live ? <Button type="button" variant="outline" size="sm" disabled={observationQuery.isFetching}
              onClick={() => void observationQuery.refetch()}>刷新指标</Button> : null}
            <Button asChild variant="outline" size="sm"><Link href={live ? marketHref : instrumentPath(target)}>查看完整行情</Link></Button>
            <Button asChild variant="outline" size="sm"><Link href={brokerHref}>记录该标的成交</Link></Button>
          </div>
        </div>
        {observation && current ? <CardDescription>{observation.trade_date} 收盘 · {current.source}
          {current.status !== "ok" ? ` · ${observationStatus[current.status]}` : ""}</CardDescription> : null}
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {!live ? <EmptyState title="请先核对证券登记状态" /> : <Tabs value={tab} onValueChange={setTab}>
          <TabsList aria-label="查看标的图表或明细">
            <TabsTrigger value="chart">策略图表</TabsTrigger>
            <TabsTrigger value="metrics">指标与行情明细</TabsTrigger>
          </TabsList>
          <TabsContent value="chart" className="flex flex-col gap-4 data-[state=inactive]:hidden">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="text-base font-semibold">{view.title}</h3>
              <FutuMarketSessionBadge availability={availability} />
              <MarketChartAdjustmentControl value={adjustment} onChange={setAdjustment} />
              {localStateBoard && local.data?.state && local.data.trade_date === observation?.trade_date ?
                <Badge variant="outline">{local.data.state.labels.map((label) => scopedRegimeLabel(label, "stock")).join("、") || "个股状态待识别"}</Badge> : null}
            </div>
            {comparison.length ? <div className="max-w-xl">
              <StrategyBoardComparison title={view.comparison === "session" ? "收盘时点收益拆分（对数口径）" : "截至收盘收益对照"}
                items={comparison.map((item) => ({
                  ...item,
                  history: (text) => <MetricHistoryButton subject={priceHistory} metric={{ ...item, unit: "percent" }}>{text}</MetricHistoryButton>,
                }))} format={formatSignedPercent} signed
                note={view.comparison === "momentum" ? "绝对涨幅按收盘价计算，相对收益为累计对数收益差。" : undefined} />
            </div> : null}
            {observationQuery.isError ? <ApiErrorAlert error={observationQuery.error} onRetry={() => void observationQuery.refetch()} /> : null}
            {!observation && current ? <p className="text-sm text-muted-foreground">
              {current.status === "ok" ? "暂无可用于计算的日线" : observationStatus[current.status]}。可刷新指标重试。
            </p> : null}
            <MarketAdjustmentNotice status={history.data?.pages.some((page) => page.adjustment_status === "partial")
              ? "partial" : history.head?.adjustment_status} showRaw={() => setAdjustment("raw")} />
            {history.isPending ? <LoadingState>正在读取日线图</LoadingState>
              : history.isError && !latest ? <ApiErrorAlert error={history.error} onRetry={() => void history.refetch()} />
              : !latest ? <EmptyState title="暂无可用的日线行情">证券已保留在跟踪列表中。</EmptyState>
              : <>
                {referencePrice != null ? <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
                  <span aria-hidden="true" className="w-6 border-t border-dashed border-primary" />
                  虚线标出截至 {referenceDay} 的此前 {view.previousHigh} 日最高价
                  <strong className="font-semibold tabular-nums text-foreground">{referencePrice.toFixed(fund ? 3 : 2)} 元</strong>
                </p> : null}
                <FutuMarketDepthLayout symbol={availability.data?.symbol ?? undefined} kind={availability.data?.kind ?? undefined}
                  active={chartActive} session={availability.data?.session}>
                <MarketPriceChart key={adjustment} rows={rows} mode="price" priceDecimals={fund ? 3 : 2} volumeUnit={fund ? "份" : "股"}
                  trendSettings={trends} referencePrice={referencePrice ?? undefined} history={history.controls} followLatest={chartActive}
                  onVisibleDatesChange={({ end }) => setVisibleThrough(end)}
                  source={{ mode: "market", subject: { ...chartPricing, scope: "price", kind, name: target.name, symbol: selectedMarket.symbol,
                    instrumentId: target.instrument_id } }} />
                </FutuMarketDepthLayout>
              </>}
            <p className="text-sm text-muted-foreground">{strategyObservations[code].inputs}</p>
          </TabsContent>
          <TabsContent value="metrics" className="flex flex-col gap-4 data-[state=inactive]:hidden">
            {observationQuery.isPending ? <LoadingState>正在计算策略指标</LoadingState>
              : observationQuery.isError ? <ApiErrorAlert error={observationQuery.error} onRetry={() => void observationQuery.refetch()} />
              : <FactGrid facts={detailMeasures(code, { observation, quote, residual: current?.residual }).map(({ key, label, value, unit }) => ({
                label, value: <MetricHistoryButton subject={instrumentHistorySubject(target, kind, key)}
                  metric={{ key, label, unit: key === "close" || key === "high5" || key === "high20" || key === "ma20" || key === "atr20" ? "price" : unit }}>
                  {formatObservation(value, unit)}
                </MetricHistoryButton>,
              }))} />}
            {current?.residual ? <p className="text-sm text-muted-foreground">
              {current.residual.industry_name ? `${current.residual.industry_name} · ` : ""}{residualStatus[current.residual.status]}
            </p> : null}
            {localStateBoard && local.data?.state ? <p className="text-sm text-muted-foreground">
              {local.data.state.labels.map((label) => scopedRegimeLabel(label, "stock")).join("、") || "个股状态待识别"}{local.data.trade_date ? ` · ${local.data.trade_date}` : ""}
            </p> : null}
            <p className="text-sm text-muted-foreground">
              上方策略指标沿用原始日线口径。相对沪深300采用同一交易日的累计对数收益差。下方行情使用「策略图表」所选复权口径。
            </p>
            {closeRows.length ? <Table aria-label="最近收盘行情">
              <TableHeader><TableRow><TableHead>交易日</TableHead><TableHead>收盘价</TableHead>
                <TableHead>最高 / 最低</TableHead><TableHead>成交额</TableHead></TableRow></TableHeader>
              <TableBody>{closeRows.slice(-5).reverse().map((row) => <TableRow key={row.trade_date}>
                <TableCell>{row.trade_date}</TableCell><TableCell className="tabular-nums">
                  <MetricHistoryButton subject={chartSubject} metric={{ key: "close", label: "收盘价", unit: "price" }}>{formatBoardValue(row.close)}</MetricHistoryButton>
                </TableCell>
                <TableCell className="whitespace-nowrap tabular-nums">
                  <MetricHistoryButton subject={priceHistory} metric={{ key: "high", label: "最高价", unit: "price" }}
                    comparison={{ key: "low", label: "最低价", unit: "price" }}>{formatBoardValue(row.high)} / {formatBoardValue(row.low)}</MetricHistoryButton>
                </TableCell>
                <TableCell className="tabular-nums">
                  <MetricHistoryButton subject={priceHistory} metric={{ key: "amount", label: "成交额", unit: "amount" }}>{marketAmount(row.amount)}</MetricHistoryButton>
                </TableCell>
              </TableRow>)}</TableBody>
            </Table> : null}
          </TabsContent>
        </Tabs>}
      </CardContent>
    </Card>
    {showProfile ? <InstrumentProfilePanel target={selectedMarket} profile={profile} quote={latest} /> : null}
  </>;
}
