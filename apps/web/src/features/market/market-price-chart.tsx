"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import dynamic from "next/dynamic";
import { useCallback, useMemo, useState, type ComponentProps } from "react";

import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/ui/feedback-state";
import { useSession } from "@/features/auth/session-context";
import type { ChartDateRange } from "@/features/metrics/chart-date-range";
import { initialIndicatorRange } from "@/features/metrics/indicator-timeline";
import { MetricChartButton } from "@/features/metrics/metric-history";
import { metricPoints, trendMetricPoints } from "@/features/metrics/metric-history-data";
import { metricSeriesCatalog } from "@/features/metrics/metric-series-catalog";
import { marketObservationTrigger, MetricSeriesChooser, MetricSeriesSelection } from "@/features/metrics/metric-series-controls";
import { metricPlotSeries, metricSourceId, type HistoryDataset, type HistoryMetric, type HistorySubject, type MetricSeries } from "@/features/metrics/metric-series";
import { useMetricSeries } from "@/features/metrics/use-metric-series";
import { shiftIsoDateMonths, todayChinaIsoDate } from "@/lib/time";
import { cn } from "@/lib/utils";

import { alignFactorAvailability, marketIndicatorPlot, marketSeriesPlacement } from "./market-indicator-plot";
import { MarketQuoteChart } from "./market-quote-chart";
import type { MarketChartProps } from "./wealth-market-chart";
import {
  recentMarketChartRange, visibleMarketChartDates, type MarketChartDates, type WealthMarketChartRow,
} from "./wealth-market-chart-data";

type PriceSource =
  | { mode: "market"; subject: HistorySubject }
  | { mode: "version"; id: string; name: string; priceUnit: "price" | "index" }
  | { mode: "stock-group"; subject: HistoryDataset };

const SeriesChart = dynamic(() => import("@/features/metrics/metric-series-chart").then((module) => module.MetricSeriesChart), {
  ssr: false, loading: () => <LoadingState>正在打开指标图表</LoadingState>,
});
const emptySeries: MetricSeries[] = [];

function fixedVersionDataset(source: Extract<PriceSource, { mode: "version" }>, rows: readonly WealthMarketChartRow[]): HistoryDataset {
  const trend = trendMetricPoints(rows);
  const metrics: HistoryMetric[] = [
    { key: "close", label: "收盘", unit: source.priceUnit, description: "所选固定行情版本每期的收盘价格或点位。" },
    { key: "ma5", label: "5 期均线 MA5", unit: source.priceUnit, description: "最近 5 根 K 线收盘价的简单移动平均。" },
    { key: "ma20", label: "20 期均线 MA20", unit: source.priceUnit, description: "最近 20 根 K 线收盘价的简单移动平均。" },
    { key: "rsi", label: "20 期相对强弱指标 RSI", unit: "number", description: "比较最近 20 根 K 线收盘价的上涨和下跌幅度，取值介于 0 与 100。" },
    { key: "momentum5", label: "5 期价格动量", unit: "percent", description: "本期收盘价较 5 期前的变化比例。" },
    { key: "change", label: "本期涨跌幅", unit: "percent", description: "本期收盘价相对上一期收盘价的涨跌比例。" },
    { key: "volume", label: "成交量", unit: "volume", chart: "bar", description: "每根柱表示该 K 线所覆盖期间的成交数量。" },
  ];
  return {
    id: source.id, name: source.name, description: "所选固定行情版本",
    points: metricPoints(rows.map((row, index) => ({ row, trend: trend[index] })), ({ row }) => row.trade_date, ({ row, trend: indicators }) => ({
      close: row.close, rsi: row.rsi_20, momentum5: row.price_momentum_5, change: row.return_ratio, volume: row.volume,
      ...indicators.values,
      ma5: row.trend?.moving_averages?.[5] ?? row.sma_5,
      ma20: row.trend?.moving_averages?.[20] ?? row.sma_20,
    })),
    metrics,
  };
}

function indicatorWindow({ start, end }: MarketChartDates): ChartDateRange {
  // 按整月扩大历史查询，拖动单根 K 线时不重复读取同一个区间。
  return { start: `${shiftIsoDateMonths(start, -1).slice(0, 7)}-01`, end: shiftIsoDateMonths(`${end.slice(0, 7)}-01`, 2) };
}

export function MarketPriceChart({ rows, period, history, source, fitViewport, onVisibleDatesChange, ...chartProps }:
  Omit<ComponentProps<typeof MarketQuoteChart>, "additionalPlots" | "seriesControls" | "seriesSelection"> & { source: PriceSource }) {
  const { user, accessToken } = useSession();
  const latest = rows.at(-1)?.trade_date ?? todayChinaIsoDate();
  const [indicatorDates, setIndicatorDates] = useState<{ period: typeof period; range: ChartDateRange }>();
  const reportVisibleDates = useCallback((dates: MarketChartDates) => {
    const window = indicatorWindow(dates);
    setIndicatorDates((previous) => previous && previous.period === period &&
      previous.range.start === window.start && previous.range.end === window.end ? previous : { period, range: window });
    onVisibleDatesChange?.(dates);
  }, [onVisibleDatesChange, period]);
  const request = indicatorDates && indicatorDates.period === period ? indicatorDates.range
    : indicatorWindow(visibleMarketChartDates(rows, recentMarketChartRange(rows, period)) ?? initialIndicatorRange(latest));
  const range = { start: request.start, end: request.end < latest ? request.end : latest };
  const [selected, setSelected] = useState<MetricSeries[]>(emptySeries);
  const subject = useMemo(() => source.mode === "version" ? fixedVersionDataset(source, rows) : source.subject, [source, rows]);
  const sourceId = metricSourceId(subject);
  const choices = useMemo(() => metricSeriesCatalog(subject, source.mode === "market"), [subject, source.mode]);
  const hasTrendSettings = Boolean(chartProps.trendSettings);
  const placement = (item: MetricSeries) => marketSeriesPlacement(item, sourceId, hasTrendSettings);
  const attached = useMemo(() => selected
    .map((item) => "points" in item.subject && metricSourceId(item.subject) === sourceId ? { ...item, subject } : item)
    .filter((item) => marketSeriesPlacement(item, sourceId, hasTrendSettings) !== "built-in"),
  [selected, sourceId, subject, hasTrendSettings]);
  const sourcesLoaded = useMetricSeries(attached, range, accessToken, user?.id);
  const plots = sourcesLoaded.map(({ item, plot, points }) => {
    const aligned = "source" in item.subject ? metricPlotSeries(item, alignFactorAvailability(points)) : plot;
    const plotted = aligned.points.filter(([date]) => date >= range.start && date <= range.end);
    return marketIndicatorPlot(item, { ...aligned, points: plotted }, sourceId);
  });
  return <div className={cn("flex min-w-0 flex-col gap-2", fitViewport && "flex-1")}>
    <MarketQuoteChart {...chartProps} fitViewport={fitViewport} key={period} rows={rows} period={period} history={history}
      volumePriceMarketBackground={source.mode === "market" && /\.(SH|SZ|BJ|CSI|CNI|SI|WI)$/.test(source.subject.symbol)}
      seriesControls={<MetricSeriesChooser choices={choices} selected={attached} onChange={setSelected} placement={placement} hideSelection
        triggerClassName={marketObservationTrigger} />}
      seriesSelection={attached.length ? <MetricSeriesSelection selected={attached} onChange={setSelected} placement={placement} /> : null}
      additionalPlots={plots} onVisibleDatesChange={reportVisibleDates} />
    {sourcesLoaded.map((result, index) => {
      if (plots[index].points.some(([, value]) => value != null) && !result.interrupted && !result.error) return null;
      const label = result.requiresLogin ? "请登录后读取" : result.pending ? "正在读取" : result.error ? "读取失败" : result.interrupted ? "部分历史读取中断"
        : result.statuses.includes("permission") ? "数据源权限不足"
          : result.statuses.includes("unconfigured") ? "行情源未配置" : "区间暂无有效值";
      return <div className="flex flex-wrap items-center gap-1 text-xs text-muted-foreground" key={result.plot.id} role="status">
        {result.plot.name} · {label}
        {result.error || result.interrupted ? <Button type="button" size="sm" variant="ghost" onClick={() => void result.refetch?.()}>重试</Button> : null}
      </div>;
    })}
  </div>;
}

export function FixedMarketMetricChart({ source, rows, metricKey, history }: {
  source: Extract<PriceSource, { mode: "version" }>; rows: readonly WealthMarketChartRow[];
  metricKey: "rsi" | "momentum5"; history: MarketChartProps["history"];
}) {
  const dataset = useMemo(() => fixedVersionDataset(source, rows), [source, rows]);
  const metric = dataset.metrics?.find(({ key }) => key === metricKey);
  if (!metric) return null;
  const selected = { subject: dataset, metric };
  const end = rows.at(-1)?.trade_date ?? todayChinaIsoDate();
  const range = { start: rows[0]?.trade_date ?? initialIndicatorRange(end).start, end };
  return <ContentLayout spacing="compact">
    <div><MetricChartButton initial={[selected]} title="固定行情指标比较">同图比较其他指标</MetricChartButton></div>
    <SeriesChart key={source.id} label={`${metric.label}历史图表`} range={range} plots={[{
      ...metricPlotSeries(selected, dataset.points), bounds: metricKey === "rsi" ? [0, 100] : undefined,
    }]} history={history ? { ...history, retry: history.loadOlder } : undefined} />
  </ContentLayout>;
}
