"use client";

// TradingView Lightweight Charts™
// Copyright (с) 2025 TradingView, Inc. https://www.tradingview.com/

import {
  AreaSeries, CandlestickSeries, ColorType, CrosshairMode, HistogramSeries, LineSeries, LineStyle, LineType, TickMarkType,
  createChart, createSeriesMarkers, type IChartApi, type LogicalRange, type MouseEventParams, type Time,
} from "lightweight-charts";
import { ChevronLeft, ChevronRight, Maximize, Minus, Plus, SkipForward } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useIsMobile } from "@/hooks/use-mobile";
import { cn } from "@/lib/utils";
import { formatHistoryValue } from "@/features/metrics/metric-series";

import { candlePatternStatus, MarketCandlePatterns } from "./market-candle-patterns";
import { MarketMaPatterns } from "./market-ma-patterns";
import { MarketTrendStages, trendStageStatus } from "./market-trend-stages";
import { formatMarketPercent, marketChange, marketTone } from "./market-monitor-client";
import { marketBarLabels, type MarketBarPeriod } from "./market-chart-period";
import { alignMarketPlot, marketIndicatorPanes, type MarketIndicatorPlot } from "./market-indicator-plot";
import {
  keyPriceLines, MarketPriceStructure, priceBiasPlot, priceEventMarkers, type KeyPriceLine, type MidpointBasis, type MidpointSource,
} from "./market-price-structure";
import { MarketRangeInspector } from "./market-range-inspector";
import { MarketPriceLabels } from "./market-price-labels";
import { MarketPricePhases, pricePhaseLabels, pricePhaseMarkers } from "./market-price-phases";
import { MarketTrendControls } from "./market-trend-controls";
import { AddedMarketIndicatorLegend, MarketIndicatorLegend, MarketTrendReadout } from "./market-trend-readout";
import { MarketVolumePrice } from "./market-volume-price";
import { MarketVolumeForecastMarker, type MarketVolumeForecast } from "./market-volume-forecast";
import { MarketIntradayVolumePrice, minuteVolumePriceLabels, minuteVolumePriceMarkers } from "./market-intraday-volume-price";
import type { MarketTrendSettings } from "./market-trend-settings";
import {
  finiteMarketValue, marketBarTick, marketCandle, marketChartTime, marketChartViewport, marketLine, marketVolume, nearMarketHistoryStart,
  recentMarketChartRange, restoreMarketChartRange, sortMarketChartRows, turnoverAverageTraces, visibleMarketChartDates,
  type MarketChartDates, type MarketChartViewport, type MarketChartViewportRef,
  type WealthMarketChartMode, type WealthMarketChartRow, type WealthMarketPriceView,
} from "./wealth-market-chart-data";
import { createMarketTrendSeries, includeZero, marketTrendPlots, type MarketPaneLocation, type MarketTrendPlots } from "./wealth-market-trend-series";

const closeView = { price: "日 K", close: "收盘走势", rsi: "RSI20", momentum: "五期价格动量" } as const;
const turnoverCompact = new Intl.NumberFormat("zh-CN", { notation: "compact", maximumFractionDigits: 1 });
const noIndicatorPlots: readonly MarketIndicatorPlot[] = [];
const indicatorColors = ["--chart-2", "--chart-3", "--chart-4", "--chart-5", "--primary"] as const;
const indicatorNumber = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const indicatorColor = (index: number) => indicatorColors[index % indicatorColors.length];

export type MarketChartHistoryControls = { pending: boolean; failed: boolean; hasMore: boolean; loadOlder: () => void; nextBefore?: string | null };
export type MarketChartProps = {
  rows: readonly WealthMarketChartRow[];
  mode: WealthMarketChartMode;
  period?: MarketBarPeriod;
  minuteTimeZone?: string;
  priceDecimals?: number;
  volumeUnit?: "股" | "份";
  volumeVisible?: boolean;
  volumeForecast?: MarketVolumeForecast | null;
  amountUnit?: "元" | "原币";
  amountVisible?: boolean;
  volumePriceVisible?: boolean;
  volumePriceMarketBackground?: boolean;
  onModeChange?: (mode: WealthMarketPriceView) => void;
  trendSettings?: MarketTrendSettings;
  onTrendChange?: (settings: MarketTrendSettings) => void;
  history?: MarketChartHistoryControls;
  viewport?: MarketChartViewportRef;
  referencePrice?: number;
  fitViewport?: boolean;
  followLatest?: boolean;
  chartControls?: ReactNode;
  dayContext?: (day: string) => ReactNode;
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
    foreground: color("--foreground"),
    axis: color("--border"),
    grid: color("--border", 0.55),
    primary: color("--primary"),
    fill: color("--primary", 0.12),
    rise: color("--market-rise"),
    fall: color("--market-fall"),
    neutral: color("--muted-foreground", 0.6),
    average: color("--chart-4"),
    indicators: indicatorColors.map((token) => color(token)),
    turnover: turnoverAverageTraces.map((trace) => color(trace.color)),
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
  mode, field, minute, priceDecimals, showVolume, showAmount, showMa5, showMa20, referencePrice, additionalPlots, addedPanes,
}: { mode: WealthMarketChartMode; field: ChartField; minute: boolean; priceDecimals: number; showVolume: boolean; showAmount: boolean; showMa5: boolean; showMa20: boolean; referencePrice?: number;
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
  const extraPaneIndices = new Map<string, number>();
  for (const [id, pane] of addedPanes) {
    if (pane.aboveBuiltIns) extraPaneIndices.set(id, chart.addPane().paneIndex());
  }
  const firstBuiltInPane = chart.panes().length;
  const turnoverFields = (["volume", "amount"] as const).filter((field) => field === "volume" ? showVolume : showAmount);
  const turnover = turnoverFields.map((id, position) => {
    const index = firstBuiltInPane + position;
    const options = {
      priceFormat: { type: "custom" as const, minMove: 0.01, formatter: turnoverCompact.format },
      priceLineVisible: false, lastValueVisible: false,
    };
    const histogram = chart.addSeries(HistogramSeries, options, index);
    const forecast = id === "volume" && !minute ? new MarketVolumeForecastMarker(palette.primary) : undefined;
    if (forecast) histogram.attachPrimitive(forecast);
    histogram.priceScale().applyOptions({ scaleMargins: { top: 0.36, bottom: 0.12 } });
    const averages = turnoverAverageTraces.map(({ window }, trace) => ({ window, series: chart.addSeries(LineSeries, {
      ...options, color: palette.turnover[trace], lineWidth: 1, crosshairMarkerVisible: false,
    }, index) }));
    return { id, index, histogram, averages, forecast };
  });
  const trend = createMarketTrendSeries(chart, plots, {
    startPane: firstBuiltInPane + turnover.length, priceFormat, axis: palette.axis, rise: palette.rise, fall: palette.fall,
  });
  let nextExtraPane = chart.panes().length;
  for (const id of addedPanes.keys()) {
    if (!extraPaneIndices.has(id)) extraPaneIndices.set(id, nextExtraPane++);
  }
  const indicators = additionalPlots.map((plot, index) => {
    const pane = plot.pane ? extraPaneIndices.get(plot.pane.id)! : 0;
    const color = palette.indicators[index % palette.indicators.length];
    const options = { lastValueVisible: false, priceLineVisible: false,
      ...(plot.zeroBaseline ? { autoscaleInfoProvider: includeZero } : {}),
      ...(!plot.pane ? { priceFormat } : {
        priceFormat: { type: "custom" as const, minMove: 0.0001, formatter: (value: number) => formatHistoryValue(value, plot.unit, true) },
      }) };
    const series = plot.chart === "bar" ? chart.addSeries(HistogramSeries, { ...options, color }, pane)
      : chart.addSeries(LineSeries, {
        ...options, color, lineWidth: 2, lineStyle: (plot.lineStyle ?? (index % 2 ? "dashed" : "solid")) === "dashed" ? LineStyle.Dashed : LineStyle.Solid,
        lineType: plot.chart === "step" ? LineType.WithSteps : LineType.Simple,
        lineVisible: plot.chart !== "points", pointMarkersVisible: plot.chart === "points",
        crosshairMarkerBackgroundColor: color,
      }, pane);
    if (plot.zeroBaseline) series.createPriceLine({
      price: 0, color: palette.text, lineStyle: LineStyle.Dashed, axisLabelVisible: false,
    });
    return series;
  });
  for (const id of extraPaneIndices.keys()) {
    const [first] = addedPanes.get(id)!.indices;
    indicators[first].priceScale().applyOptions({ scaleMargins: { top: 0.34, bottom: 0.12 },
      invertScale: additionalPlots[first].unit === "rank" });
  }
  const panes = [
    ...turnover.map(({ id, index }) => ({ id, index })), ...trend.panes,
    ...[...extraPaneIndices].map(([id, index]) => ({ id, index, added: true } as const)),
  ].sort((left, right) => left.index - right.index);
  let keyPrices = "";
  const colors = {
    support: palette.fall, resistance: palette.rise, midpoint: palette.average,
    event: palette.primary, swing: palette.text,
  };
  const keyLabels = mode === "price" || mode === "close"
    ? new MarketPriceLabels(colors, palette.surface, palette.foreground, palette.font) : undefined;
  if (keyLabels) primary.attachPrimitive(keyLabels);
  const volumeForecastMarker = turnover.find(({ id }) => id === "volume")?.forecast;
  const structureMarkers = mode === "price" || mode === "close"
    ? createSeriesMarkers(primary, [], { autoScale: false }) : undefined;
  let markedRows: readonly WealthMarketChartRow[] | undefined;
  let markedEvents = false;
  let markedPhases = false;
  return {
    primary,
    panes,
    setVolumeForecast(forecast: MarketVolumeForecast | undefined, last: WealthMarketChartRow) {
      volumeForecastMarker?.setForecast(forecast, last.volume);
    },
    setKeyPrices(lines: readonly KeyPriceLine[], firstDate: string) {
      const signature = JSON.stringify([firstDate, lines]);
      if (signature === keyPrices) return;
      keyPrices = signature;
      keyLabels?.setLines(lines, firstDate);
    },
    setPriceEvents(rows: readonly WealthMarketChartRow[], showEvents: boolean, showPhases: boolean) {
      if (markedRows === rows && markedEvents === showEvents && markedPhases === showPhases) return;
      markedRows = rows;
      markedEvents = showEvents;
      markedPhases = showPhases;
      if (!structureMarkers) return;
      const events = showEvents && minute ? minuteVolumePriceMarkers(rows, palette.rise, palette.fall)
        : showEvents && mode === "price" ? priceEventMarkers(rows, palette.rise, palette.fall) : [];
      if (showPhases) {
        events.push(...pricePhaseMarkers(rows, {
          base: palette.primary, shakeout: palette.turnover[0], advance: palette.rise, distribution: palette.average,
        }));
        events.sort((left, right) => String(left.time).localeCompare(String(right.time)));
      }
      structureMarkers.setMarkers(events);
    },
    update(points: readonly WealthMarketChartRow[], plots: readonly MarketIndicatorPlot[]) {
      if (primary.seriesType() === "Candlestick") primary.setData(points.map(marketCandle));
      else primary.setData(points.map((point) => marketLine(point, field)));
      for (const { series, value } of overlays) series.setData(points.map((point) => marketLine(point, value)));
      for (const { id, histogram, averages } of turnover) {
        histogram.setData(points.map((point) => marketVolume(point, palette.rise, palette.fall, palette.neutral, id)));
        for (const { window, series } of averages) {
          series.setData(points.map((point, index) => {
            const time = marketChartTime(point.trade_date);
            const value = point.turnover_averages?.[id][window];
            if (!finiteMarketValue(value)) return { time };
            const nextValue = points[index + 1]?.turnover_averages?.[id][window];
            return { time, value, ...(!finiteMarketValue(nextValue) ? { color: "transparent" } : {}) };
          }));
        }
      }
      trend.update(points);
      if (indicators.length) {
        const dates = points.map((point) => point.trade_date);
        indicators.forEach((series, index) => {
          const plot = plots[index];
          const aligned = alignMarketPlot(plot, dates);
          series.setData(aligned.map(({ time, value }, position) => {
            const stamp = marketChartTime(time);
            if (value == null) return { time: stamp };
            const next = aligned[position + 1];
            // 折线由每个左端点决定线段颜色，隐去跨缺值、午休和跨交易日的连线。
            const gap = plot.breakAtMinuteGaps && next &&
              (next.value == null || Date.parse(next.time) - Date.parse(time) > 60_000);
            return { time: stamp, value, ...(gap ? { color: "transparent" } : {}) };
          }));
        });
      }
    },
    remove() {
      structureMarkers?.detach();
      if (keyLabels) primary.detachPrimitive(keyLabels);
      [...indicators].reverse().forEach((series) => chart.removeSeries(series));
      trend.remove();
      for (const { averages, histogram, forecast } of turnover.toReversed()) {
        if (forecast) histogram.detachPrimitive(forecast);
        for (const { series } of averages) chart.removeSeries(series);
        chart.removeSeries(histogram);
      }
      for (const { series } of overlays) chart.removeSeries(series);
      chart.removeSeries(primary);
    },
  };
}

type IndicatorLocation = MarketPaneLocation | { id: string; index: number; added: true };
type IndicatorBounds = IndicatorLocation & { top: number; width: number; height: number };

function observeIndicatorPanes(
  chart: IChartApi, container: HTMLElement, panes: readonly IndicatorLocation[], update: (bounds: IndicatorBounds[]) => void,
) {
  let previousHeight = 0;
  function readBounds() {
    const top = container.getBoundingClientRect().top;
    const chartPanes = chart.panes();
    const height = container.clientHeight;
    if (panes.length && height > 0 && height !== previousHeight) {
      previousHeight = height;
      const available = height - (chart.timeScale().height() || 26) - panes.length;
      const sizes = panes.map(({ id }) => id === "volume" || id === "amount"
        ? { min: 28, preferred: 42 } : { min: 30, preferred: 50 });
      const minimum = sizes.reduce((sum, { min }) => sum + min, 0);
      const preferred = sizes.reduce((sum, size) => sum + size.preferred, 0);
      const budget = Math.max(minimum, Math.min(preferred, available * 0.39));
      const proportion = (budget - minimum) / (preferred - minimum);
      // 副图保留读数和走势所需的高度，其余空间留给价格主图。
      chartPanes[0]?.setStretchFactor(Math.max(1, available - budget));
      panes.forEach(({ index }, position) => {
        const size = sizes[position];
        chartPanes[index]?.setStretchFactor(size.min + (size.preferred - size.min) * proportion);
      });
    }
    update(panes.flatMap((pane) => {
      const { index } = pane;
      const element = chartPanes[index]?.getHTMLElement();
      if (!element) return [];
      const size = chart.paneSize(index);
      return size.width > 0
        ? [{ ...pane, ...size, top: Math.round(element.getBoundingClientRect().top - top) }]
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
  lastRange?: LogicalRange;
  stopObservingPanes?: () => void;
  report: (range: LogicalRange | null) => void;
};

export function WealthMarketChart({
  rows, mode, period = "day", minuteTimeZone, priceDecimals = 2, volumeUnit, volumeVisible = true, volumeForecast,
  amountUnit = "元", amountVisible = true,
  volumePriceVisible = true, volumePriceMarketBackground = false,
  onModeChange, trendSettings, onTrendChange, history, viewport, referencePrice,
  fitViewport = false, followLatest = false, chartControls, dayContext, seriesControls, seriesSelection, additionalPlots: externalPlots = noIndicatorPlots, onVisibleDatesChange,
}: MarketChartProps) {
  const isMobile = useIsMobile();
  const minute = Boolean(minuteTimeZone);
  const windowPeriod = minute ? mode === "close" ? "intraday" : "minute" : period;
  const marketDay = useMemo(() => minuteTimeZone ? new Intl.DateTimeFormat("sv-SE", {
    timeZone: minuteTimeZone, year: "numeric", month: "2-digit", day: "2-digit",
  }) : undefined, [minuteTimeZone]);
  const minuteLabel = useMemo(() => minuteTimeZone ? new Intl.DateTimeFormat("zh-CN", {
    timeZone: minuteTimeZone, month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  }) : null, [minuteTimeZone]);
  const element = useRef<HTMLDivElement>(null);
  const runtime = useRef<MarketChartRuntime | null>(null);
  const localViewport = useRef<MarketChartViewportRef["current"]>(null);
  const viewState = viewport ?? localViewport;
  const historyRef = useRef(history);
  const visibleDatesListener = useRef(onVisibleDatesChange);
  const preserveExplicitSelection = useRef(false);
  const minuteModeSwitch = useRef<{ mode: WealthMarketPriceView; viewport: MarketChartViewport | null; date?: string } | undefined>(undefined);
  const [visibleDates, setVisibleDates] = useState<MarketChartDates | null>(null);
  const [activeDate, setActiveDate] = useState<string>();
  const [keyboardDate, setKeyboardDate] = useState("");
  const [failed, setFailed] = useState(false);
  const [indicatorBounds, setIndicatorBounds] = useState<IndicatorBounds[]>([]);
  const [showKeyLines, setShowKeyLines] = useState(true);
  const [showExtendedTrends, setShowExtendedTrends] = useState(false);
  const [midpointSource, setMidpointSource] = useState<MidpointSource>("large");
  const [midpointBasis, setMidpointBasis] = useState<MidpointBasis>("body");
  const [selectedBiasWindow, setBiasWindow] = useState<number>();
  const [showBias, setShowBias] = useState(false);
  const [expiredVolumeForecast, setExpiredVolumeForecast] = useState<string>();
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
  const biasWindows = trends?.ma.filter(({ visible }, index) => index < 3 || visible).map(({ window }) => window);
  const biasWindow = selectedBiasWindow !== undefined && biasWindows?.includes(selectedBiasWindow)
    ? selectedBiasWindow : biasWindows?.[1];
  const biasAvailable = biasWindow !== undefined && points.some((point) => point.price_structure?.bias[biasWindow] != null);
  const additionalPlots = useMemo(() => {
    const bias = showBias && biasWindow !== undefined && biasAvailable ? priceBiasPlot(points, biasWindow) : null;
    return bias ? [...externalPlots, bias] : externalPlots;
  }, [biasAvailable, biasWindow, externalPlots, points, showBias]);
  const hasMaPatterns = candleAvailable || points.some((row) => row.trend?.ma_patterns != null);
  const daily = !minute && period === "day";
  const priceViewLabel = daily ? closeView.price : marketBarLabels[period];
  const closeLabel = minute ? "分时走势" : closeView.close;
  const viewLabel = minute ? displayMode === "price" ? "分钟K" : closeLabel : displayMode === "price" ? priceViewLabel : closeView[displayMode];
  const trendPlots = useMemo(() => marketTrendPlots(points, trends, daily, minute), [points, trends, daily, minute]);
  const extraTrendPanes = Number(trendPlots.slopes.some((series) => series.populated)) +
    Number(Boolean(trendPlots.acceleration?.populated)) +
    Number(trendPlots.quality.some((series) => series.populated));
  const addedPanes = useMemo(() => marketIndicatorPanes(additionalPlots), [additionalPlots]);
  const hasOverlays = additionalPlots.some((plot) => !plot.pane);
  const alignedIndicators = useMemo(() => {
    const dates = points.map((point) => point.trade_date);
    return additionalPlots.map((plot) => new Map(alignMarketPlot(plot, dates).map((datum) => [datum.time, datum.value])));
  }, [additionalPlots, points]);
  const showVolume = volumeVisible && isPriceView &&
    points.some((row) => finiteMarketValue(row.volume) && row.volume >= 0);
  const forecastClosesAt = volumeForecast?.closes_at;
  const forecast = daily && showVolume && volumeForecast && forecastClosesAt !== expiredVolumeForecast
    && volumeForecast.trade_date === points.at(-1)?.trade_date
    ? volumeForecast : undefined;
  useEffect(() => {
    if (!forecastClosesAt) return;
    const timer = window.setTimeout(() => setExpiredVolumeForecast(forecastClosesAt),
      Math.max(0, Date.parse(forecastClosesAt) - Date.now()));
    return () => window.clearTimeout(timer);
  }, [forecastClosesAt]);
  const showAmount = amountVisible && isPriceView &&
    points.some((row) => finiteMarketValue(row.amount) && row.amount >= 0);
  const showVolumePrice = volumePriceVisible && isPriceView &&
    (minute || points.some((row) => row.volume_price && (finiteMarketValue(row.volume) || finiteMarketValue(row.amount))));
  const showEvents = minute ? showVolumePrice : showKeyLines;
  const showPhases = daily && isPriceView && points.some((row) => row.price_phase != null);
  const showMa5 = !trends && showOhlc && points.some((row) => finiteMarketValue(row.sma_5));
  const showMa20 = !trends && showOhlc && points.some((row) => finiteMarketValue(row.sma_20));
  const field = mode === "rsi" ? "rsi_20" : mode === "momentum" ? "price_momentum_5" : "close";
  const canPlot = showOhlc ? candleAvailable : points.some((row) => finiteMarketValue(row[field]));
  const selectedIndex = (activeDate ? byDate.get(activeDate) : undefined) ?? points.length - 1;
  const selected = points[selectedIndex];
  const keyLines = useMemo(() => showKeyLines && isPriceView
    ? keyPriceLines(selected?.price_structure, midpointSource, midpointBasis, priceDecimals) : [],
  [showKeyLines, isPriceView, selected?.price_structure, midpointSource, midpointBasis, priceDecimals]);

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
    const minuteTick = minuteTimeZone ? new Intl.DateTimeFormat("zh-CN", {
      timeZone: minuteTimeZone, hour: "2-digit", minute: "2-digit", hourCycle: "h23",
    }) : null;
    const dayTick = minuteTimeZone ? new Intl.DateTimeFormat("zh-CN", {
      timeZone: minuteTimeZone, month: "numeric", day: "numeric",
    }) : null;
    let instance: IChartApi;
    try {
      instance = createChart(element.current, {
        autoSize: true,
        layout: {
          background: { type: ColorType.Solid, color: palette.surface },
          textColor: palette.text, fontFamily: palette.font, fontSize: 11, attributionLogo: true,
          panes: { separatorColor: palette.axis, separatorHoverColor: palette.grid },
        },
        localization: { locale: "zh-CN", timeFormatter: (time: Time) => minuteLabel && typeof time === "number"
          ? minuteLabel.format(time * 1000) : timeLabel(time) },
        grid: { vertLines: { color: palette.grid }, horzLines: { color: palette.grid } },
        crosshair: {
          mode: CrosshairMode.Normal,
          vertLine: { color: palette.text, style: LineStyle.Dashed, labelBackgroundColor: palette.primary },
          horzLine: { color: palette.text, style: LineStyle.Dashed, labelBackgroundColor: palette.primary },
        },
        rightPriceScale: { borderColor: palette.axis, scaleMargins: { top: 0.08, bottom: 0.08 } },
        timeScale: { borderColor: palette.axis, rightOffset: 2, fixLeftEdge: !minute,
          lockVisibleTimeRangeOnResize: true, minBarSpacing: minute ? 0.35 : 2, timeVisible: minute,
          secondsVisible: false,
          tickMarkFormatter(time: Time, type: TickMarkType) {
            if (minuteTick && dayTick && typeof time === "number") {
              return (type >= TickMarkType.Time ? minuteTick : dayTick).format(time * 1000);
            }
            return marketBarTick(timeLabel(time), period,
              type === TickMarkType.Year ? "year" : type === TickMarkType.Month ? "month" : "day");
          },
        },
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
        const movingEarlier = current.lastRange && range.from < current.lastRange.from - 0.01;
        current.lastRange = range;
        viewState.current = marketChartViewport(current.points, range);
        const dates = visibleMarketChartDates(current.points, range);
        if (dates) {
          setVisibleDates((previous) => previous?.start === dates.start && previous.end === dates.end ? previous : dates);
          visibleDatesListener.current?.(dates);
        }
        const loader = historyRef.current;
        if (loader?.hasMore && !loader.pending && !loader.failed && (!minute || movingEarlier) &&
          nearMarketHistoryStart(range)) loader.loadOlder();
      },
    };
    runtime.current = current;
    instance.timeScale().subscribeVisibleLogicalRangeChange(current.report);
    const selectBarFromChart = ({ time, sourceEvent }: MouseEventParams) => {
      if (!current.restoring && sourceEvent && time !== undefined) {
        setActiveDate(minute && typeof time === "number" ? new Date(time * 1000).toISOString() : timeLabel(time));
      }
    };
    const selectHoveredBar = (event: MouseEventParams) => {
      // 页面滚动可能把图表移到静止指针下方，直到指针主动移动才切换所选日期。
      if (!preserveExplicitSelection.current) selectBarFromChart(event);
    };
    const selectTappedBar = (event: MouseEventParams) => {
      preserveExplicitSelection.current = false;
      selectBarFromChart(event);
    };
    instance.subscribeCrosshairMove(selectHoveredBar);
    instance.subscribeClick(selectTappedBar);
    return () => {
      if (current.frame !== undefined) cancelAnimationFrame(current.frame);
      current.stopObservingPanes?.();
      instance.timeScale().unsubscribeVisibleLogicalRangeChange(current.report);
      instance.unsubscribeCrosshairMove(selectHoveredBar);
      instance.unsubscribeClick(selectTappedBar);
      instance.remove();
      runtime.current = null;
    };
  }, [canPlot, minute, minuteLabel, minuteTimeZone, period, viewState]);

  useEffect(() => {
    const current = runtime.current;
    const container = element.current;
    if (!current || !container || !points.length) return;
    const signature = JSON.stringify([
      displayMode, priceDecimals, showVolume, showAmount, showMa5, showMa20, referencePrice,
      additionalPlots.map(({ id, unit, unitLabel, chart, pane }) => [id, unit, unitLabel, chart, pane?.id, pane?.aboveBuiltIns]),
      [trendPlots.ma, trendPlots.slopes, trendPlots.acceleration ? [trendPlots.acceleration] : [], trendPlots.quality]
        .map((series) => series.filter((plot) => plot.populated).map((plot) => [plot.label, plot.color])),
    ]);
    if (current.points === points && current.drawingKey === signature && current.plots === additionalPlots) {
      current.drawing?.setKeyPrices(keyLines, points[0].trade_date);
      current.drawing?.setPriceEvents(points, showEvents, showPhases);
      current.drawing?.setVolumeForecast(forecast, points[points.length - 1]);
      return;
    }
    if (current.frame !== undefined) cancelAnimationFrame(current.frame);
    const firstDraw = !current.points.length;
    const scale = current.instance.timeScale();
    const previousRange = scale.getVisibleLogicalRange();
    const previousLast = current.points.at(-1)?.trade_date;
    const switching = minuteModeSwitch.current?.mode === displayMode ? minuteModeSwitch.current : undefined;
    const followNewBar = !switching && (minute || followLatest) && previousRange && previousLast && previousRange.to >= current.points.length - 1 &&
      previousLast < points.at(-1)!.trade_date;
    current.restoring = true;
    try {
      if (current.drawingKey !== signature || !current.drawing) {
        current.stopObservingPanes?.();
        current.drawing?.remove();
        current.drawing = createMarketDrawing(current.instance, current.palette, trendPlots, {
          mode: displayMode, field, minute, priceDecimals, showVolume, showAmount, showMa5, showMa20, referencePrice, additionalPlots, addedPanes,
        });
        current.stopObservingPanes = observeIndicatorPanes(current.instance, container, current.drawing.panes, (next) => {
          setIndicatorBounds((previous) => previous.length === next.length && previous.every((pane, index) =>
            pane.id === next[index].id && pane.top === next[index].top &&
            pane.width === next[index].width && pane.height === next[index].height) ? previous : next);
        });
        current.drawingKey = signature;
      }
      current.drawing.update(points, additionalPlots);
      current.drawing.setVolumeForecast(forecast, points[points.length - 1]);
      current.drawing.setKeyPrices(keyLines, points[0].trade_date);
      current.drawing.setPriceEvents(points, showEvents, showPhases);
      // 旧日期在补入历史后会获得新的逻辑索引，按交易日锚点恢复视窗。
      const restored = restoreMarketChartRange(points, switching?.viewport ?? viewState.current);
      let range = restored ?? recentMarketChartRange(points, windowPeriod, marketDay);
      if (followNewBar && restored) {
        const previousAt = points.findIndex((point) => point.trade_date === previousLast);
        const defaults = recentMarketChartRange(current.points, windowPeriod, marketDay);
        const followedDefault = Math.abs(previousRange.from - defaults.from) <= 1 &&
          Math.abs(previousRange.to - defaults.to) <= 1;
        if (followedDefault) range = recentMarketChartRange(points, windowPeriod, marketDay);
        else if (previousAt >= 0) {
          const appended = points.length - previousAt - 1;
          range = { from: range.from + appended, to: range.to + appended };
        }
      }
      current.points = points;
      current.plots = additionalPlots;
      const apply = () => {
        if (range) scale.setVisibleLogicalRange(range);
        else scale.fitContent();
      };
      apply();
      if (range) viewState.current = marketChartViewport(points, range);
      setFailed(false);
      current.frame = requestAnimationFrame(() => {
        current.frame = undefined;
        if (firstDraw || switching) apply();
        if (switching && minuteModeSwitch.current === switching) {
          minuteModeSwitch.current = undefined;
          const date = switching.date;
          const index = date === undefined ? undefined : byDate.get(date);
          const price = index === undefined ? undefined : points[index]?.close;
          if (date !== undefined && index !== undefined && range.from <= index && index <= range.to &&
              finiteMarketValue(price) && current.drawing) {
            current.instance.setCrosshairPosition(price, marketChartTime(date), current.drawing.primary);
          }
        }
        current.restoring = false;
        current.lastRange = scale.getVisibleLogicalRange() ?? undefined;
        current.report(scale.getVisibleLogicalRange());
      });
    } catch {
      current.restoring = false;
      setFailed(true);
    }
  }, [canPlot, points, byDate, viewState, displayMode, field, priceDecimals, showVolume, showAmount, showMa5, showMa20, trendPlots, referencePrice, additionalPlots, addedPanes, keyLines, showEvents, showPhases, minute, windowPeriod, marketDay, followLatest, forecast]);
  const change = selected?.return_ratio ?? marketChange(selected?.close ?? null, selected?.previous_close ?? null);
  const number = (value: number | null | undefined, formatter = price) => finiteMarketValue(value) ? formatter.format(value) : "—";

  function setViewRange(range: { from: number; to: number }, reset = false) {
    const current = runtime.current;
    if (!current) return;
    if (reset) current.lastRange = undefined;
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

  function changeView(view: WealthMarketPriceView) {
    if (minute && view !== displayMode) {
      const current = runtime.current;
      const range = !current?.restoring ? current?.instance.timeScale().getVisibleLogicalRange() : null;
      // 重建价格序列会暂时清空时间轴，先保存当下的视窗与选中分钟。
      minuteModeSwitch.current = {
        mode: view,
        viewport: current && range ? marketChartViewport(current.points, range) : viewState.current,
        date: activeDate,
      };
      if (activeDate) preserveExplicitSelection.current = true;
    }
    onModeChange?.(view);
  }

  function chooseDate(event: KeyboardEvent<HTMLDivElement>) {
    if (event.target !== event.currentTarget || !points.length) return;
    const keys: Record<string, number> = {
      ArrowLeft: Math.max(0, selectedIndex - 1), ArrowRight: Math.min(points.length - 1, selectedIndex + 1),
      Home: 0, End: points.length - 1,
    };
    const next = keys[event.key];
    if (next === undefined) return;
    event.preventDefault();
    selectBar(next);
  }

  function selectBar(next: number) {
    const point = points[next];
    if (!point) return;
    preserveExplicitSelection.current = true;
    const current = runtime.current;
    const range = current?.instance.timeScale().getVisibleLogicalRange();
    if (range && (next < range.from || next > range.to)) {
      const offset = next < range.from ? next - range.from : next - range.to;
      setViewRange({ from: range.from + offset, to: range.to + offset });
    }
    const value = point[field];
    if (current?.drawing && finiteMarketValue(value)) current.instance.setCrosshairPosition(value, marketChartTime(point.trade_date), current.drawing.primary);
    else current?.instance.clearCrosshairPosition();
    setActiveDate(point.trade_date);
    const summary = mode === "momentum" ? formatMarketPercent(value ?? null) : number(value);
    const patterns = showOhlc ? point.candle_patterns?.map((tag) => `${tag.label}${candlePatternStatus(tag, point.trade_date) ?? ""}`) ?? [] : [];
    const stages = showOhlc ? point.trend_stages?.filter((stage) => showExtendedTrends || stage.scope !== "extended")
      .map(({ label, status }) => `${label}${trendStageStatus[status]}`) ?? [] : [];
    const averages = isPriceView ? [...new Set(point.trend?.ma_patterns?.map(({ label, status }) =>
      status === "observing" ? `${label}观察中` : label,
    ))] : [];
    const volumePrice = showVolumePrice && minute ? minuteVolumePriceLabels(point.intraday_volume_price)
      : showVolumePrice && point.volume_price ? [
      point.volume_price.analysis?.combination_label,
      ...(point.volume_price.analysis?.setups.map(({ label }) => label) ?? []),
      ...point.volume_price.tags.map(({ label }) => label),
    ].filter(Boolean) : [];
    const phases = showPhases && point.price_phase ? pricePhaseLabels(point.price_phase) : [];
    setKeyboardDate([minuteLabel?.format(new Date(point.trade_date)) ?? point.trade_date, summary, ...patterns, ...stages, ...averages, ...volumePrice, ...phases].join("，"));
  }

  const hasAnalysis = !minute && Boolean(selected && canPlot && (showOhlc || isPriceView && selected.price_structure || hasMaPatterns && trends));
  const analysis = hasAnalysis ? <div className="grid min-w-0 grid-cols-[minmax(0,1fr)] content-start">
      {selected && canPlot && showOhlc ? <MarketCandlePatterns tags={selected.candle_patterns} tradeDate={selected.trade_date} /> : null}
      {selected && canPlot && showOhlc ? <MarketTrendStages stages={selected.trend_stages}
        extended={showExtendedTrends} onExtended={setShowExtendedTrends} /> : null}
      {selected && canPlot && isPriceView && selected.price_structure ? <MarketPriceStructure
        row={selected} formatPrice={price.format} source={midpointSource} onSource={setMidpointSource}
        basis={midpointBasis} onBasis={setMidpointBasis} lines={showKeyLines} onLines={setShowKeyLines}
        windows={biasWindows ?? []} biasWindow={biasWindow} onBiasWindow={setBiasWindow}
        biasVisible={showBias} onBiasVisible={setShowBias} biasAvailable={biasAvailable} /> : null}
      {selected && canPlot && hasMaPatterns && trends ? <MarketMaPatterns trend={selected.trend}
        tradeDate={selected.trade_date} settings={trends} formatPrice={price.format} /> : null}
    </div> : null;

  return (
    <Card variant="flat" className={cn("min-w-0 overflow-hidden", fitViewport && "min-h-min flex-1")}>
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-x-2 gap-y-1 border-b border-border px-2 py-1 sm:px-3">
        {chartControls ? <div className="flex min-w-0 basis-full flex-wrap items-center gap-1 sm:basis-auto sm:gap-2">{chartControls}</div> : null}
        <div className="flex min-w-0 flex-wrap items-center sm:mr-auto">
          {onModeChange ? (
            <div className="flex flex-wrap items-center gap-1" role="group" aria-label="图形类型">
              {(["price", "close"] as const).map((view) => (
                <Button key={view} variant={displayMode === view ? "secondary" : "ghost"} size="sm" className="h-7 px-2 text-xs"
                  disabled={view === "price" && !candleAvailable}
                  aria-pressed={displayMode === view} onClick={() => changeView(view)}>{view === "price" ? "K 线" : closeLabel}</Button>
              ))}
            </div>
          ) : <span className="text-sm font-medium">{viewLabel}</span>}
        </div>
        <div className="flex min-w-0 flex-wrap items-center gap-0.5" role="group" aria-label="图表工具">
          {trends && onTrendChange ? <MarketTrendControls settings={trends} onChange={onTrendChange} daily={daily} minute={minute} /> : null}
          {seriesControls}
          {!minute && isPriceView && canPlot && !failed && visibleDates && points.length > 1 && (
            <MarketRangeInspector points={points} dates={visibleDates} format={price.format} candles={showOhlc}
              onSelect={(day) => {
                const index = byDate.get(day);
                if (index !== undefined) selectBar(index);
              }}
              onRange={(start) => {
                const from = points.findIndex((row) => row.trade_date >= start);
                if (from < 0) return;
                preserveExplicitSelection.current = false;
                setViewRange({ from: from - 0.5, to: points.length - 0.5 }, true);
                setActiveDate(undefined);
              }} />
          )}
          {history?.hasMore ? <Button type="button" variant="outline" size="sm" className="px-2"
            disabled={history.pending} onClick={history.loadOlder}>更早行情</Button> : null}
          <Button variant="ghost" size="icon" className="size-7" disabled={failed || !canPlot || points.length < 2}
            aria-label="放大图表" title="放大" onClick={() => zoom(0.72)}><Plus aria-hidden="true" /></Button>
          <Button variant="ghost" size="icon" className="size-7" disabled={failed || !canPlot || points.length < 2}
            aria-label="缩小图表" title="缩小" onClick={() => zoom(1.4)}><Minus aria-hidden="true" /></Button>
          <Button variant="ghost" size="icon" className="size-7" disabled={failed || !canPlot}
            aria-label={history ? "回到最新行情" : "显示完整区间"} title={history ? "回到最新行情" : "显示完整区间"}
            onClick={() => {
              const scale = runtime.current?.instance.timeScale();
              preserveExplicitSelection.current = false;
              if (history) {
                setViewRange(recentMarketChartRange(points, windowPeriod, marketDay), true);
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
      {seriesSelection ? <div className="min-w-0 shrink-0 border-b border-border px-3 py-1">{seriesSelection}</div> : null}
      {selected && canPlot ? (
        <div className="flex shrink-0 flex-wrap items-center gap-x-3 gap-y-0.5 px-2 py-1 sm:px-3">
          <time data-market-chart-date dateTime={selected.trade_date} aria-label={minute ? "所选分钟" : daily ? "交易日" : "本期最后交易日"}
            className="whitespace-nowrap text-xs font-semibold tabular-nums">{minuteLabel?.format(new Date(selected.trade_date)) ?? selected.trade_date}</time>
          <dl aria-label="所选交易日行情" className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-0.5 text-xs tabular-nums max-sm:order-last max-sm:basis-full sm:gap-x-3">
            {showOhlc || minute ? (
              <>
                <ChartValue label="开" value={number(selected.open)} />
                <ChartValue label="高" value={number(selected.high)} />
                <ChartValue label="低" value={number(selected.low)} />
              </>
            ) : null}
            <ChartValue label={mode === "price" || mode === "close" ? "收" : closeView[mode]}
              value={mode === "momentum" ? formatMarketPercent(selected[field] ?? null) :
                number(selected[field], mode === "rsi" ? indicatorNumber : price)} />
            {!minute && change !== null && (mode === "price" || mode === "close") ?
              <ChartValue label="涨跌幅" value={formatMarketPercent(change)} labelClassName="max-sm:sr-only" className={marketTone(change)} /> : null}
            {showMa5 ? <ChartValue label="MA5" value={number(selected.sma_5)} className="text-primary" /> : null}
            {showMa20 ? <ChartValue label="MA20" value={number(selected.sma_20)} className="text-chart-4" /> : null}
          </dl>
          <div className="flex items-center gap-0.5" role="group" aria-label="所选 K 线">
            <Button type="button" variant="ghost" size="icon" className="size-7" aria-label="查看前一根 K 线"
              disabled={selectedIndex <= 0} onClick={() => selectBar(selectedIndex - 1)}><ChevronLeft aria-hidden="true" /></Button>
            <Button type="button" variant="ghost" size="icon" className="size-7" aria-label="查看后一根 K 线"
              disabled={selectedIndex >= points.length - 1} onClick={() => selectBar(selectedIndex + 1)}><ChevronRight aria-hidden="true" /></Button>
            {analysis ? <Popover>
              <PopoverTrigger asChild><Button type="button" variant="outline" size="sm" className="h-7 px-2 text-xs">图表分析</Button></PopoverTrigger>
              <PopoverContent aria-label="所选 K 线图表分析" align="start"
                className="grid max-h-[min(65dvh,var(--radix-popover-content-available-height))] w-[min(23rem,calc(100vw-1.5rem))] gap-1 overflow-y-auto overscroll-contain p-2">
                {visibleDates ? <p className="px-2 py-1 text-xs tabular-nums text-muted-foreground" aria-label="当前可见交易日">
                {visibleDates.start} 至 {visibleDates.end}
              </p> : null}
              {analysis}
                {isMobile && selected && showOhlc ? <PricePosition row={selected} daily={daily} /> : null}
              </PopoverContent>
            </Popover> : null}
          </div>
          {daily && dayContext?.(selected.trade_date)}
          {visibleDates && (minute || !isMobile) ? <span className={cn("text-xs tabular-nums text-muted-foreground", isMobile && "sr-only")}
            aria-label={minute ? "当前可见时间" : "当前可见交易日"}>
            {minuteLabel?.format(new Date(visibleDates.start)) ?? visibleDates.start} 至 {minuteLabel?.format(new Date(visibleDates.end)) ?? visibleDates.end}
          </span> : null}
        </div>
      ) : null}
      {selected && canPlot && showVolumePrice ? minuteTimeZone
        ? <MarketIntradayVolumePrice point={selected.intraday_volume_price} timeZone={minuteTimeZone} />
        : <MarketVolumePrice point={selected.volume_price}
          tradeDate={selected.trade_date} price={price} mainland={volumePriceMarketBackground} /> : null}
      {selected?.price_phase && canPlot && showPhases ? <MarketPricePhases phase={selected.price_phase} price={price} /> : null}

      {selected && hasOverlays ? <dl aria-label="主图叠加指标"
        className="flex shrink-0 flex-wrap gap-x-3 gap-y-0.5 px-3 py-1 text-xs tabular-nums">
        {additionalPlots.map((plot, index) => !plot.pane ? <div key={plot.id} className="flex min-w-0 items-center gap-1.5">
          <span aria-hidden="true" className="h-0.5 w-3 shrink-0" style={{ backgroundColor: `hsl(var(${indicatorColor(index)}))` }} />
          <dt className="break-words">{plot.label}</dt>
          <dd className="shrink-0 font-semibold">{formatHistoryValue(alignedIndicators[index].get(selected.trade_date), plot.unit)}</dd>
        </div> : null)}
      </dl> : null}
      {selected && (trends || !isMobile && canPlot && showOhlc) ? <div className="flex shrink-0 flex-wrap items-center border-b border-border/60 max-sm:[@media(max-height:720px)]:hidden">
        {trends ? <MarketTrendReadout row={selected} plots={trendPlots} formatPrice={price.format} /> : null}
        {!isMobile && canPlot && showOhlc ? <PricePosition row={selected} daily={daily} /> : null}
      </div> : null}
      <span id={helpId} className="sr-only">{history ? "向右拖动图表可加载更早行情。" : ""}使用鼠标滚轮缩放，或按左右方向键、Home 和 End 浏览行情。{showOhlc && hasAnalysis ? "K 线形态随选中日期切换。" : ""}</span>
      <span role="status" className="sr-only">{keyboardDate}</span>
      {canPlot ? (
        <div className={cn("relative", fitViewport && "flex flex-1 flex-col", failed && "hidden")}>
          <div ref={element} role="region" aria-label={`${viewLabel}行情图表`} aria-describedby={helpId}
            tabIndex={failed ? -1 : 0} onKeyDown={chooseDate} onPointerMove={() => { preserveExplicitSelection.current = false; }}
            style={{ "--market-subpane-height": `${(fitViewport ? 40 : 54) *
              (addedPanes.size + extraTrendPanes + Number(showVolume) + Number(showAmount))}px` } as CSSProperties}
            className={cn("relative z-0 w-full min-w-0 outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring",
              fitViewport ? "min-h-[calc(8.5rem+var(--market-subpane-height))] flex-1 max-sm:[@media(max-height:720px)]:min-h-[calc(7rem+var(--market-subpane-height))]" :
                isPriceView ? "h-[calc(21rem+var(--market-subpane-height))] sm:h-[calc(27rem+var(--market-subpane-height))]" : "h-56")} />
          {selected ? indicatorBounds.map((location) => {
            const { id, top, width, height } = location;
            const compact = width < 520 || height < 40;
            const added = "added" in location ? addedPanes.get(id) : undefined;
            return <div key={id} className="pointer-events-none absolute left-2 z-[1] flex pr-2" style={{ top, maxWidth: width - 8 }}>
              {added ? <AddedMarketIndicatorLegend pane={added} date={selected.trade_date} compact={compact} daily={daily}
                minuteLabel={minuteLabel?.format(new Date(selected.trade_date))}
                series={added.indices.map((index) => ({ plot: additionalPlots[index], color: `hsl(var(${indicatorColor(index)}))`,
                  value: alignedIndicators[index].get(selected.trade_date) }))} /> : "added" in location ? null
                : <MarketIndicatorLegend pane={location.id} row={selected} plots={trendPlots} volumeUnit={volumeUnit} amountUnit={amountUnit}
                  forecast={forecast?.trade_date === selected.trade_date ? forecast : undefined}
                  minuteLabel={minuteLabel?.format(new Date(selected.trade_date))} compact={compact} daily={daily} />}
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
  return <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-0.5 px-2 py-1 text-xs sm:px-3">
    <span className="font-medium">{daily ? "日内价格区间" : "本期价格区间"}</span>
    <span className="flex w-28 items-center gap-1.5 text-muted-foreground sm:w-36" aria-hidden="true">低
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

function ChartValue({ label, value, className, labelClassName }: {
  label: string; value: string; className?: string; labelClassName?: string;
}) {
  return <div className="flex gap-1 whitespace-nowrap"><dt className={cn("text-muted-foreground", labelClassName)}>{label}</dt><dd className={cn("font-medium", className)}>{value}</dd></div>;
}
