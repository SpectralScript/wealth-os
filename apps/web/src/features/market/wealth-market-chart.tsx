"use client";

// TradingView Lightweight Charts™
// Copyright (с) 2025 TradingView, Inc. https://www.tradingview.com/

import {
  AreaSeries, CandlestickSeries, ColorType, CrosshairMode, HistogramSeries, LineSeries, LineStyle, LineType,
  createChart, type IChartApi, type LogicalRange, type Time,
} from "lightweight-charts";
import { Maximize, Minus, Plus, SkipForward } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import { cn } from "@/lib/utils";
import { formatHistoryValue } from "@/features/metrics/metric-series";

import { formatMarketPercent, marketChange, marketTone } from "./market-monitor-client";
import { marketBarLabels, type MarketBarPeriod } from "./market-chart-period";
import { alignMarketPlot, marketIndicatorPanes, type MarketIndicatorPlot } from "./market-indicator-plot";
import { MarketTrendControls } from "./market-trend-controls";
import { AddedMarketIndicatorLegend, MarketIndicatorLegend, MarketTrendReadout } from "./market-trend-readout";
import type { MarketTrendSettings } from "./market-trend-settings";
import {
  finiteMarketValue, marketCandle, marketChartViewport, marketLine, marketVolume, nearMarketHistoryStart,
  recentMarketChartRange, restoreMarketChartRange, sortMarketChartRows, visibleMarketChartDates,
  type MarketChartDates, type MarketChartViewportRef,
  type WealthMarketChartMode, type WealthMarketChartRow, type WealthMarketPriceView,
} from "./wealth-market-chart-data";
import { createMarketTrendSeries, marketTrendPlots, type MarketPaneLocation, type MarketTrendPlots } from "./wealth-market-trend-series";

const closeView = { price: "日 K", close: "收盘走势", rsi: "RSI20", momentum: "五期价格动量" } as const;
const volumeCompact = new Intl.NumberFormat("zh-CN", { notation: "compact", maximumFractionDigits: 1 });
const noIndicatorPlots: readonly MarketIndicatorPlot[] = [];
const indicatorColors = ["--chart-2", "--chart-3", "--chart-4", "--chart-5", "--primary"] as const;
const indicatorNumber = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const indicatorColor = (index: number) => indicatorColors[index % indicatorColors.length];

export type MarketChartHistoryControls = { pending: boolean; failed: boolean; hasMore: boolean; loadOlder: () => void; nextBefore?: string | null };
export type MarketChartProps = {
  rows: readonly WealthMarketChartRow[];
  mode: WealthMarketChartMode;
  period?: MarketBarPeriod;
  priceDecimals?: number;
  volumeUnit?: "股" | "份";
  onModeChange?: (mode: WealthMarketPriceView) => void;
  trendSettings?: MarketTrendSettings;
  onTrendChange?: (settings: MarketTrendSettings) => void;
  history?: MarketChartHistoryControls;
  viewport?: MarketChartViewportRef;
  referencePrice?: number;
  seriesControls?: ReactNode;
  seriesSelection?: ReactNode;
  additionalPlots?: readonly MarketIndicatorPlot[];
  onVisibleDatesChange?: (dates: MarketChartDates) => void;
};

function chartTheme(node: HTMLElement) {
  const style = getComputedStyle(node);
  const color = (name: string, opacity = 1) => `hsl(${style.getPropertyValue(name).trim()} / ${opacity})`;
  return {
    surface: color("--card"),
    text: color("--muted-foreground"),
    axis: color("--border"),
    grid: color("--border", 0.55),
    primary: color("--primary"),
    fill: color("--primary", 0.12),
    rise: color("--market-rise"),
    fall: color("--market-fall"),
    neutral: color("--muted-foreground", 0.6),
    average: color("--chart-4"),
    indicators: indicatorColors.map((token) => color(token)),
    font: style.fontFamily,
  };
}

function timeLabel(time: Time) {
  if (typeof time === "object") {
    return `${time.year}-${String(time.month).padStart(2, "0")}-${String(time.day).padStart(2, "0")}`;
  }
  return typeof time === "string" ? time : new Date(time * 1000).toISOString().slice(0, 10);
}

type ChartField = "close" | "rsi_20" | "price_momentum_5";

function createMarketDrawing(chart: IChartApi, palette: ReturnType<typeof chartTheme>, plots: MarketTrendPlots, {
  mode, field, priceDecimals, showVolume, showMa5, showMa20, referencePrice, additionalPlots, addedPanes,
}: { mode: WealthMarketChartMode; field: ChartField; priceDecimals: number; showVolume: boolean; showMa5: boolean; showMa20: boolean; referencePrice?: number;
  additionalPlots: readonly MarketIndicatorPlot[]; addedPanes: ReturnType<typeof marketIndicatorPanes>;
}) {
  const priceFormat = { type: "price" as const, precision: priceDecimals, minMove: 10 ** -priceDecimals };
  const primary = mode === "price"
    ? chart.addSeries(CandlestickSeries, {
        upColor: palette.rise, downColor: palette.fall,
        wickUpColor: palette.rise, wickDownColor: palette.fall, borderVisible: false, priceFormat,
      })
    : mode === "close"
      ? chart.addSeries(AreaSeries, { lineColor: palette.primary, topColor: palette.fill, bottomColor: palette.surface, lineWidth: 2, priceFormat })
      : chart.addSeries(LineSeries, {
          color: palette.primary, lineWidth: 2, priceFormat: mode === "momentum"
            ? { type: "custom", minMove: 0.0001, formatter: formatMarketPercent } : priceFormat,
        });
  if (mode === "rsi") primary.priceScale().setVisibleRange({ from: 0, to: 100 });
  if ((mode === "price" || mode === "close") && finiteMarketValue(referencePrice)) {
    primary.createPriceLine({ price: referencePrice, color: palette.primary, lineWidth: 1,
      lineStyle: LineStyle.Dashed, axisLabelVisible: false });
  }
  const overlays = ([
    [showMa5, "sma_5", palette.primary], [showMa20, "sma_20", palette.average],
  ] as const).flatMap(([visible, value, color]) => visible ? [{ value, series: chart.addSeries(LineSeries, {
    color, lineWidth: 1, priceFormat, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false,
  }) }] : []);
  const volume = showVolume ? chart.addSeries(HistogramSeries, {
    priceFormat: { type: "custom", minMove: 1, formatter: volumeCompact.format },
    priceLineVisible: false, lastValueVisible: false,
  }, 1) : undefined;
  if (volume) {
    volume.priceScale().applyOptions({ scaleMargins: { top: 0.36, bottom: 0.12 } });
    chart.panes()[1]?.setStretchFactor(0.3);
  }
  const trend = createMarketTrendSeries(chart, plots, {
    startPane: showVolume ? 2 : 1, priceFormat, axis: palette.axis, rise: palette.rise, fall: palette.fall,
  });
  const firstExtraPane = chart.panes().length;
  const extraPaneIndices = new Map([...addedPanes.keys()].map((id, index) => [id, firstExtraPane + index]));
  const indicators = additionalPlots.map((plot, index) => {
    const pane = plot.pane ? extraPaneIndices.get(plot.pane.id)! : 0;
    const color = palette.indicators[index % palette.indicators.length];
    const options = { lastValueVisible: false, priceLineVisible: false,
      ...(!plot.pane ? { priceFormat } : {
        priceFormat: { type: "custom" as const, minMove: 0.0001, formatter: (value: number) => formatHistoryValue(value, plot.unit, true) },
      }) };
    const series = plot.chart === "bar" ? chart.addSeries(HistogramSeries, { ...options, color }, pane)
      : chart.addSeries(LineSeries, {
        ...options, color, lineWidth: 2, lineStyle: index % 2 ? LineStyle.Dashed : LineStyle.Solid,
        lineType: plot.chart === "step" ? LineType.WithSteps : LineType.Simple,
        lineVisible: plot.chart !== "points", pointMarkersVisible: plot.chart === "points",
      }, pane);
    return series;
  });
  for (const [id, pane] of extraPaneIndices) {
    const [first] = addedPanes.get(id)!.indices;
    chart.panes()[pane]?.setStretchFactor(0.42);
    indicators[first].priceScale().applyOptions({ scaleMargins: { top: 0.34, bottom: 0.12 },
      invertScale: additionalPlots[first].unit === "rank" });
  }
  return {
    primary,
    panes: [...(volume ? [{ id: "volume", index: 1 } as const] : []), ...trend.panes,
      ...[...extraPaneIndices].map(([id, index]) => ({ id, index, added: true } as const))],
    update(points: readonly WealthMarketChartRow[], plots: readonly MarketIndicatorPlot[]) {
      if (primary.seriesType() === "Candlestick") primary.setData(points.map(marketCandle));
      else primary.setData(points.map((point) => marketLine(point, field)));
      for (const { series, value } of overlays) series.setData(points.map((point) => marketLine(point, value)));
      volume?.setData(points.map((point) => marketVolume(point, palette.rise, palette.fall, palette.neutral)));
      trend.update(points);
      if (indicators.length) {
        const dates = points.map((point) => point.trade_date);
        indicators.forEach((series, index) => series.setData(alignMarketPlot(plots[index], dates)));
      }
    },
    remove() {
      [...indicators].reverse().forEach((series) => chart.removeSeries(series));
      trend.remove();
      if (volume) chart.removeSeries(volume);
      for (const { series } of overlays) chart.removeSeries(series);
      chart.removeSeries(primary);
    },
  };
}

type IndicatorLocation = MarketPaneLocation | { id: string; index: number; added: true };
type IndicatorBounds = IndicatorLocation & { top: number; width: number };

function observeIndicatorPanes(
  chart: IChartApi, container: HTMLElement, panes: readonly IndicatorLocation[], update: (bounds: IndicatorBounds[]) => void,
) {
  function readBounds() {
    const top = container.getBoundingClientRect().top;
    const chartPanes = chart.panes();
    update(panes.flatMap((pane) => {
      const { index } = pane;
      const element = chartPanes[index]?.getHTMLElement();
      return element && chart.paneSize(index).width > 0
        ? [{ ...pane, top: Math.round(element.getBoundingClientRect().top - top), width: chart.paneSize(index).width }]
        : [];
    }));
  }
  const observer = new ResizeObserver(readBounds);
  const frame = requestAnimationFrame(() => {
    const chartPanes = chart.panes();
    observer.observe(container);
    for (const pane of chartPanes) {
      const element = pane.getHTMLElement();
      // 表格行的尺寸通知可能先于图表重排，画布尺寸能反映最终副图高度。
      const surface = element?.querySelector("canvas");
      if (surface) observer.observe(surface);
      else if (element) observer.observe(element);
    }
    readBounds();
  });
  return () => {
    cancelAnimationFrame(frame);
    observer.disconnect();
  };
}

type MarketChartRuntime = {
  instance: IChartApi;
  palette: ReturnType<typeof chartTheme>;
  drawing?: ReturnType<typeof createMarketDrawing>;
  drawingKey?: string;
  points: readonly WealthMarketChartRow[];
  plots?: readonly MarketIndicatorPlot[];
  restoring: boolean;
  frame?: number;
  stopObservingPanes?: () => void;
  report: (range: LogicalRange | null) => void;
};

export function WealthMarketChart({
  rows, mode, period = "day", priceDecimals = 2, volumeUnit, onModeChange, trendSettings, onTrendChange, history, viewport, referencePrice,
  seriesControls, seriesSelection, additionalPlots = noIndicatorPlots, onVisibleDatesChange,
}: MarketChartProps) {
  const element = useRef<HTMLDivElement>(null);
  const runtime = useRef<MarketChartRuntime | null>(null);
  const localViewport = useRef<MarketChartViewportRef["current"]>(null);
  const viewState = viewport ?? localViewport;
  const historyRef = useRef(history);
  const visibleDatesListener = useRef(onVisibleDatesChange);
  const [visibleDates, setVisibleDates] = useState<MarketChartDates | null>(null);
  const [activeDate, setActiveDate] = useState<string>();
  const [keyboardDate, setKeyboardDate] = useState("");
  const [failed, setFailed] = useState(false);
  const [indicatorBounds, setIndicatorBounds] = useState<IndicatorBounds[]>([]);
  const helpId = useId();
  const points = useMemo(() => sortMarketChartRows(rows), [rows]);
  const byDate = useMemo(() => new Map(points.map((point, index) => [point.trade_date, index])), [points]);
  const price = useMemo(() => new Intl.NumberFormat("zh-CN", {
    minimumFractionDigits: priceDecimals,
    maximumFractionDigits: priceDecimals,
  }), [priceDecimals]);
  const candleAvailable = points.some((row) => "close" in marketCandle(row));
  const displayMode = mode === "price" && !candleAvailable && points.some((row) => finiteMarketValue(row.close))
    ? "close" : mode;
  const showOhlc = displayMode === "price";
  const isPriceView = mode === "price" || mode === "close";
  const trends = isPriceView ? trendSettings : undefined;
  const daily = period === "day";
  const priceViewLabel = daily ? closeView.price : marketBarLabels[period];
  const viewLabel = displayMode === "price" ? priceViewLabel : closeView[displayMode];
  const trendPlots = useMemo(() => marketTrendPlots(points, trends, daily), [points, trends, daily]);
  const extraTrendPanes = Number(trendPlots.slopes.some((series) => series.populated)) +
    Number(Boolean(trendPlots.acceleration?.populated)) +
    Number(trendPlots.quality.some((series) => series.populated));
  const addedPanes = useMemo(() => marketIndicatorPanes(additionalPlots), [additionalPlots]);
  const hasOverlays = additionalPlots.some((plot) => !plot.pane);
  const alignedIndicators = useMemo(() => {
    const dates = points.map((point) => point.trade_date);
    return additionalPlots.map((plot) => new Map(alignMarketPlot(plot, dates).map((datum) => [datum.time, datum.value])));
  }, [additionalPlots, points]);
  const showVolume = isPriceView &&
    points.some((row) => finiteMarketValue(row.volume) && row.volume >= 0);
  const showMa5 = !trends && showOhlc && points.some((row) => finiteMarketValue(row.sma_5));
  const showMa20 = !trends && showOhlc && points.some((row) => finiteMarketValue(row.sma_20));
  const field = mode === "rsi" ? "rsi_20" : mode === "momentum" ? "price_momentum_5" : "close";
  const canPlot = showOhlc ? candleAvailable : points.some((row) => finiteMarketValue(row[field]));

  useEffect(() => {
    historyRef.current = history;
    const current = runtime.current;
    if (current?.points === points) current.report(current.instance.timeScale().getVisibleLogicalRange());
  }, [history, points]);

  useEffect(() => {
    visibleDatesListener.current = onVisibleDatesChange;
  }, [onVisibleDatesChange]);

  useEffect(() => {
    if (!element.current || !canPlot) return;
    const palette = chartTheme(element.current);
    let instance: IChartApi;
    try {
      instance = createChart(element.current, {
        autoSize: true,
        layout: {
          background: { type: ColorType.Solid, color: palette.surface },
          textColor: palette.text, fontFamily: palette.font, fontSize: 11, attributionLogo: true,
          panes: { separatorColor: palette.axis, separatorHoverColor: palette.grid },
        },
        localization: { locale: "zh-CN", timeFormatter: timeLabel },
        grid: { vertLines: { color: palette.grid }, horzLines: { color: palette.grid } },
        crosshair: {
          mode: CrosshairMode.Normal,
          vertLine: { color: palette.text, style: LineStyle.Dashed, labelBackgroundColor: palette.primary },
          horzLine: { color: palette.text, style: LineStyle.Dashed, labelBackgroundColor: palette.primary },
        },
        rightPriceScale: { borderColor: palette.axis, scaleMargins: { top: 0.08, bottom: 0.08 } },
        timeScale: { borderColor: palette.axis, rightOffset: 2, fixLeftEdge: true,
          lockVisibleTimeRangeOnResize: true, minBarSpacing: 2, timeVisible: false },
        handleScroll: { mouseWheel: false, vertTouchDrag: false },
        handleScale: { mouseWheel: true, pinch: true },
        kineticScroll: { mouse: false, touch: true },
      });
    } catch {
      setFailed(true);
      return;
    }
    const current: MarketChartRuntime = {
      instance, palette, points: [], restoring: true,
      report(range) {
        if (!range || current.restoring || !current.points.length) return;
        viewState.current = marketChartViewport(current.points, range);
        const dates = visibleMarketChartDates(current.points, range);
        if (dates) {
          setVisibleDates((previous) => previous?.start === dates.start && previous.end === dates.end ? previous : dates);
          visibleDatesListener.current?.(dates);
        }
        const loader = historyRef.current;
        if (loader?.hasMore && !loader.pending && !loader.failed && nearMarketHistoryStart(range)) loader.loadOlder();
      },
    };
    runtime.current = current;
    instance.timeScale().subscribeVisibleLogicalRangeChange(current.report);
    instance.subscribeCrosshairMove(({ time }) => {
      if (!current.restoring && time !== undefined) setActiveDate(timeLabel(time));
    });
    return () => {
      if (current.frame !== undefined) cancelAnimationFrame(current.frame);
      current.stopObservingPanes?.();
      instance.timeScale().unsubscribeVisibleLogicalRangeChange(current.report);
      instance.remove();
      runtime.current = null;
    };
  }, [canPlot, viewState]);

  useEffect(() => {
    const current = runtime.current;
    const container = element.current;
    if (!current || !container || !points.length) return;
    const signature = JSON.stringify([
      displayMode, priceDecimals, showVolume, showMa5, showMa20, referencePrice,
      additionalPlots.map(({ id, unit, unitLabel, chart, pane }) => [id, unit, unitLabel, chart, pane?.id]),
      [trendPlots.ma, trendPlots.slopes, trendPlots.acceleration ? [trendPlots.acceleration] : [], trendPlots.quality]
        .map((series) => series.filter((plot) => plot.populated).map((plot) => [plot.label, plot.color])),
    ]);
    if (current.points === points && current.drawingKey === signature && current.plots === additionalPlots) return;
    if (current.frame !== undefined) cancelAnimationFrame(current.frame);
    const firstDraw = !current.points.length;
    const scale = current.instance.timeScale();
    current.restoring = true;
    try {
      if (current.drawingKey !== signature || !current.drawing) {
        current.stopObservingPanes?.();
        current.drawing?.remove();
        current.drawing = createMarketDrawing(current.instance, current.palette, trendPlots, {
          mode: displayMode, field, priceDecimals, showVolume, showMa5, showMa20, referencePrice, additionalPlots, addedPanes,
        });
        current.stopObservingPanes = observeIndicatorPanes(current.instance, container, current.drawing.panes, (next) => {
          setIndicatorBounds((previous) => previous.length === next.length && previous.every((pane, index) =>
            pane.id === next[index].id && pane.top === next[index].top && pane.width === next[index].width) ? previous : next);
        });
        current.drawingKey = signature;
      }
      current.drawing.update(points, additionalPlots);
      current.points = points;
      current.plots = additionalPlots;
      // 旧日期在补入历史后会获得新的逻辑索引，按交易日锚点恢复视窗。
      const range = restoreMarketChartRange(points, viewState.current) ??
        recentMarketChartRange(points);
      const apply = () => {
        if (range) scale.setVisibleLogicalRange(range);
        else scale.fitContent();
      };
      apply();
      if (range) viewState.current = marketChartViewport(points, range);
      setFailed(false);
      current.frame = requestAnimationFrame(() => {
        current.frame = undefined;
        if (firstDraw) apply();
        current.restoring = false;
        current.report(scale.getVisibleLogicalRange());
      });
    } catch {
      current.restoring = false;
      setFailed(true);
    }
  }, [canPlot, points, viewState, displayMode, field, priceDecimals, showVolume, showMa5, showMa20, trendPlots, referencePrice, additionalPlots, addedPanes]);

  const selectedIndex = (activeDate ? byDate.get(activeDate) : undefined) ?? points.length - 1;
  const selected = points[selectedIndex];
  const change = selected?.return_ratio ?? marketChange(selected?.close ?? null, selected?.previous_close ?? null);
  const number = (value: number | null | undefined, formatter = price) => finiteMarketValue(value) ? formatter.format(value) : "—";

  function setViewRange(range: { from: number; to: number }) {
    const current = runtime.current;
    if (!current) return;
    viewState.current = marketChartViewport(current.points, range);
    current.instance.timeScale().setVisibleLogicalRange(range);
  }

  function zoom(factor: number) {
    const scale = runtime.current?.instance.timeScale();
    const range = scale?.getVisibleLogicalRange();
    if (!scale || !range) return;
    const width = Math.min(points.length + 2, Math.max(Math.min(6, points.length), (range.to - range.from) * factor));
    const end = Math.max(width - 1, Math.min(points.length + 1, range.to));
    setViewRange({ from: end - width, to: end });
  }

  function chooseDate(event: KeyboardEvent<HTMLDivElement>) {
    const current = runtime.current;
    if (event.target !== event.currentTarget || !current?.drawing) return;
    const keys: Record<string, number> = {
      ArrowLeft: Math.max(0, selectedIndex - 1), ArrowRight: Math.min(points.length - 1, selectedIndex + 1),
      Home: 0, End: points.length - 1,
    };
    const next = keys[event.key];
    if (next === undefined) return;
    event.preventDefault();
    const point = points[next];
    const scale = current.instance.timeScale();
    const range = scale.getVisibleLogicalRange();
    if (range && (next < range.from || next > range.to)) {
      const offset = next < range.from ? next - range.from : next - range.to;
      setViewRange({ from: range.from + offset, to: range.to + offset });
    }
    const value = point[field];
    if (finiteMarketValue(value)) current.instance.setCrosshairPosition(value, point.trade_date, current.drawing.primary);
    else current.instance.clearCrosshairPosition();
    setActiveDate(point.trade_date);
    setKeyboardDate(`${point.trade_date} ${mode === "momentum" ? formatMarketPercent(value ?? null) : number(value)}`);
  }

  return (
    <Card variant="flat" className="min-w-0 overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-3 py-2">
        <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1.5">
          {onModeChange ? (
            <div className="flex flex-wrap items-center gap-1" role="group" aria-label="图形类型">
              {(["price", "close"] as const).map((view) => (
                <Button key={view} variant={displayMode === view ? "secondary" : "ghost"} size="sm" className="max-sm:px-2"
                  disabled={view === "price" && !candleAvailable}
                  aria-pressed={displayMode === view} onClick={() => onModeChange(view)}>{view === "price" ? priceViewLabel : closeView[view]}</Button>
              ))}
            </div>
          ) : <span className="text-sm font-medium">{viewLabel}</span>}
          {visibleDates ? <span className="text-xs tabular-nums text-muted-foreground" aria-label="当前可见交易日">
            {visibleDates.start} 至 {visibleDates.end}
          </span> : null}
        </div>
        <div className="flex min-w-0 flex-wrap items-center gap-1.5" role="group" aria-label="图表工具">
          {trends && onTrendChange ? <MarketTrendControls settings={trends} onChange={onTrendChange} daily={daily} /> : null}
          {seriesControls}
          <Button variant="ghost" size="icon" className="size-8" disabled={failed || !canPlot || points.length < 2}
            aria-label="放大图表" title="放大" onClick={() => zoom(0.72)}><Plus aria-hidden="true" /></Button>
          <Button variant="ghost" size="icon" className="size-8" disabled={failed || !canPlot || points.length < 2}
            aria-label="缩小图表" title="缩小" onClick={() => zoom(1.4)}><Minus aria-hidden="true" /></Button>
          <Button variant="ghost" size="icon" className="size-8" disabled={failed || !canPlot}
            aria-label={history ? "回到最新行情" : "显示完整区间"} title={history ? "回到最新行情" : "显示完整区间"}
            onClick={() => {
              const scale = runtime.current?.instance.timeScale();
              if (history) {
                setViewRange(recentMarketChartRange(points));
                setActiveDate(undefined);
              } else {
                scale?.fitContent();
                setActiveDate(undefined);
              }
            }}>
            {history ? <SkipForward aria-hidden="true" /> : <Maximize aria-hidden="true" />}
          </Button>
        </div>
      </div>
      {seriesSelection ? <div className="min-w-0 border-b border-border px-3 py-2">{seriesSelection}</div> : null}
      {selected && canPlot ? (
        <dl aria-label="所选交易日行情" className="flex flex-wrap items-center gap-x-4 gap-y-1 px-3 pt-2.5 text-xs tabular-nums">
          <div className="font-semibold"><dt className="sr-only">{daily ? "交易日" : "本期最后交易日"}</dt><dd data-market-chart-date>{selected.trade_date}</dd></div>
          {showOhlc ? (
            <>
              <ChartValue label="开" value={number(selected.open)} />
              <ChartValue label="高" value={number(selected.high)} />
              <ChartValue label="低" value={number(selected.low)} />
            </>
          ) : null}
          <ChartValue label={mode === "price" || mode === "close" ? "收" : closeView[mode]}
            value={mode === "momentum" ? formatMarketPercent(selected[field] ?? null) :
              number(selected[field], mode === "rsi" ? indicatorNumber : price)} />
          {change !== null && (mode === "price" || mode === "close") ?
            <ChartValue label="涨跌幅" value={formatMarketPercent(change)} className={marketTone(change)} /> : null}
          {showMa5 ? <ChartValue label="MA5" value={number(selected.sma_5)} className="text-primary" /> : null}
          {showMa20 ? <ChartValue label="MA20" value={number(selected.sma_20)} className="text-chart-4" /> : null}
        </dl>
      ) : null}
      {selected && hasOverlays ? <dl aria-label="主图叠加指标"
        className="flex flex-wrap gap-x-4 gap-y-1 px-3 py-2 text-xs tabular-nums">
        {additionalPlots.map((plot, index) => !plot.pane ? <div key={plot.id} className="flex min-w-0 items-center gap-1.5">
          <span aria-hidden="true" className="h-0.5 w-3 shrink-0" style={{ backgroundColor: `hsl(var(${indicatorColor(index)}))` }} />
          <dt className="break-words">{plot.label}</dt>
          <dd className="shrink-0 font-semibold">{formatHistoryValue(alignedIndicators[index].get(selected.trade_date), plot.unit)}</dd>
        </div> : null)}
      </dl> : null}
      {selected && canPlot && showOhlc ? <PricePosition row={selected} daily={daily} /> : null}
      {selected && trends ? <MarketTrendReadout row={selected} plots={trendPlots} formatPrice={price.format} /> : null}
      <span id={helpId} className="sr-only">{history ? "水平拖动图表可加载更早行情。" : ""}使用鼠标滚轮缩放，或按左右方向键、Home 和 End 浏览行情。</span>
      <span role="status" className="sr-only">{keyboardDate}</span>
      {canPlot ? (
        <div className={cn("relative", failed && "hidden")}>
          <div ref={element} role="region" aria-label={`${viewLabel}行情图表`} aria-describedby={helpId}
            tabIndex={failed ? -1 : 0} onKeyDown={chooseDate}
            style={{ "--market-subpane-height": `${96 * (addedPanes.size + extraTrendPanes)}px` } as CSSProperties}
            className={cn("relative z-0 w-full min-w-0 outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring",
              isPriceView ? "h-[calc(21rem+var(--market-subpane-height))] sm:h-[calc(27rem+var(--market-subpane-height))]" : "h-56")} />
          {selected ? indicatorBounds.map((location) => {
            const { id, top, width } = location;
            const compact = width < 520;
            const added = "added" in location ? addedPanes.get(id) : undefined;
            return <div key={id} className="pointer-events-none absolute left-2 z-[1] flex pr-2" style={{ top, maxWidth: width - 8 }}>
              {added ? <AddedMarketIndicatorLegend pane={added} date={selected.trade_date} compact={compact} daily={daily}
                series={added.indices.map((index) => ({ plot: additionalPlots[index], color: `hsl(var(${indicatorColor(index)}))`,
                  value: alignedIndicators[index].get(selected.trade_date) }))} /> : "added" in location ? null
                : <MarketIndicatorLegend pane={location.id} row={selected} plots={trendPlots} volumeUnit={volumeUnit} compact={compact} daily={daily} />}
            </div>;
          }) : null}
          {history?.pending || history?.failed ? <div className="pointer-events-none absolute left-2 top-2 z-10 flex min-h-8 items-center gap-2 rounded-md border bg-card px-2 text-xs text-muted-foreground shadow-sm">
            <span role="status">{history.pending ? "正在加载历史行情…" : "历史行情加载失败"}</span>
            {history.failed && !history.pending && history.hasMore ? <Button type="button" variant="ghost" size="sm"
              className="pointer-events-auto h-7" onClick={history.loadOlder}>重试</Button> : null}
          </div> : null}
        </div>
      ) : null}
      {failed || !canPlot ? (
        <div className="p-3">
          <EmptyState title={failed ? "图表暂不可用" : "所选区间暂无可绘制的数据"}>
            可在下方明细中查看数值。
          </EmptyState>
        </div>
      ) : null}
    </Card>
  );
}

function PricePosition({ row, daily }: { row: WealthMarketChartRow; daily: boolean }) {
  const { open, high, low, close } = row;
  if (!finiteMarketValue(open) || !finiteMarketValue(high) || !finiteMarketValue(low) || !finiteMarketValue(close) ||
    high < low || Math.min(open, close) < low || Math.max(open, close) > high) return null;
  const span = high - low;
  const position = (value: number) => span > 0 ? 100 * (value - low) / span : 50;
  const start = position(open);
  const end = position(close);
  const color = close === open ? "--muted-foreground" : close > open ? "--market-rise" : "--market-fall";
  return <div className="mx-3 mt-2 mb-1 grid min-w-0 items-center gap-x-3 gap-y-1 border-y border-border/55 py-2 text-xs sm:grid-cols-[auto_minmax(5rem,14rem)_auto]">
    <span className="font-medium">{daily ? "日内价格区间" : "本期价格区间"}</span>
    <span className="flex items-center gap-2 text-muted-foreground" aria-hidden="true">低
      <span className="relative h-2 flex-1 rounded-full bg-muted">
        <span className="absolute inset-y-0 rounded-full" style={{
          left: `${Math.min(start, end)}%`, width: `${Math.abs(end - start)}%`, backgroundColor: `hsl(var(${color}) / 0.6)`,
        }} />
        <span className="absolute top-1/2 size-2 -translate-x-1/2 -translate-y-1/2 rounded-full border border-foreground bg-card" style={{ left: `${start}%` }} />
        <span className="absolute top-1/2 size-2 -translate-x-1/2 -translate-y-1/2 rotate-45 border border-card"
          style={{ left: `${end}%`, backgroundColor: `hsl(var(${color}))` }} />
      </span>高
    </span>
    <span className="tabular-nums text-muted-foreground">
      {span === 0 ? "高低价相同" : `开在区间 ${Math.round(start)}% · 收在 ${Math.round(end)}%`}
    </span>
  </div>;
}

function ChartValue({ label, value, className }: { label: string; value: string; className?: string }) {
  return <div className="flex gap-1.5"><dt className="text-muted-foreground">{label}</dt><dd className={cn("font-medium", className)}>{value}</dd></div>;
}
