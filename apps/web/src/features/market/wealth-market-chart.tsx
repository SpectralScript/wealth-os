"use client";

// TradingView Lightweight Charts™
// Copyright (с) 2025 TradingView, Inc. https://www.tradingview.com/

import {
  AreaSeries, CandlestickSeries, ColorType, CrosshairMode, HistogramSeries, LineSeries, LineStyle,
  createChart, type IChartApi, type MouseEventHandler, type Time,
} from "lightweight-charts";
import { Maximize, Minus, Plus } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import { cn } from "@/lib/utils";

import { formatMarketPercent, marketChange, marketTone } from "./market-monitor-client";
import { MarketTrendControls } from "./market-trend-controls";
import { MarketTrendReadout } from "./market-trend-readout";
import type { MarketTrendSettings } from "./market-trend-settings";
import {
  finiteMarketValue, marketCandle, marketLine, marketVolume, sortMarketChartRows,
  type WealthMarketChartMode, type WealthMarketChartRow, type WealthMarketPriceView,
} from "./wealth-market-chart-data";
import { addMarketTrendSeries, marketTrendPlots } from "./wealth-market-trend-series";

const closeView = { price: "日 K", close: "收盘走势", rsi: "RSI20", momentum: "五期价格动量" } as const;
const volumeCompact = new Intl.NumberFormat("zh-CN", { notation: "compact", maximumFractionDigits: 1 });
const indicatorNumber = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });

type MarketChartProps = {
  rows: readonly WealthMarketChartRow[];
  mode: WealthMarketChartMode;
  priceDecimals?: number;
  volumeUnit?: "股" | "份";
  onModeChange?: (mode: WealthMarketPriceView) => void;
  trendSettings?: MarketTrendSettings;
  onTrendChange?: (settings: MarketTrendSettings) => void;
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
    rise: color("--danger"),
    fall: color("--success"),
    neutral: color("--muted-foreground", 0.6),
    average: color("--warning"),
    font: style.fontFamily,
  };
}

function timeLabel(time: Time) {
  if (typeof time === "object") {
    return `${time.year}-${String(time.month).padStart(2, "0")}-${String(time.day).padStart(2, "0")}`;
  }
  return typeof time === "string" ? time : new Date(time * 1000).toISOString().slice(0, 10);
}

export function WealthMarketChart({
  rows, mode, priceDecimals = 2, volumeUnit, onModeChange, trendSettings, onTrendChange,
}: MarketChartProps) {
  const element = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const moveCrosshair = useRef<((index: number) => void) | null>(null);
  const viewState = useRef<{ points: readonly WealthMarketChartRow[]; range: { from: number; to: number } } | null>(null);
  const [activeIndex, setActiveIndex] = useState<number>();
  const [keyboardDate, setKeyboardDate] = useState("");
  const [failed, setFailed] = useState(false);
  const helpId = useId();
  const points = useMemo(() => sortMarketChartRows(rows), [rows]);
  const price = useMemo(() => new Intl.NumberFormat("zh-CN", {
    minimumFractionDigits: priceDecimals,
    maximumFractionDigits: priceDecimals,
  }), [priceDecimals]);
  const showOhlc = mode === "price";
  const isPriceView = mode === "price" || mode === "close";
  const trends = isPriceView ? trendSettings : undefined;
  const trendPlots = useMemo(() => marketTrendPlots(points, trends), [points, trends]);
  const extraTrendPanes = Number(trendPlots.slopes.some((series) => series.populated)) +
    Number(Boolean(trendPlots.acceleration?.populated)) +
    Number(trendPlots.quality.some((series) => series.populated));
  const showVolume = isPriceView &&
    points.some((row) => finiteMarketValue(row.volume) && row.volume >= 0);
  const showMa5 = !trends && showOhlc && points.some((row) => finiteMarketValue(row.sma_5));
  const showMa20 = !trends && showOhlc && points.some((row) => finiteMarketValue(row.sma_20));
  const field = mode === "rsi" ? "rsi_20" : mode === "momentum" ? "price_momentum_5" : "close";
  const candleAvailable = points.some((row) => "close" in marketCandle(row));
  const canPlot = showOhlc ? candleAvailable : points.some((row) => finiteMarketValue(row[field]));

  useEffect(() => {
    if (!element.current || !canPlot) return;
    const palette = chartTheme(element.current);
    let instance: IChartApi | undefined;
    let onMove: MouseEventHandler<Time> | undefined;
    setFailed(false);
    setActiveIndex(undefined);
    setKeyboardDate("");
    try {
      instance = createChart(element.current, {
        autoSize: true,
        layout: {
          background: { type: ColorType.Solid, color: palette.surface },
          textColor: palette.text,
          fontFamily: palette.font,
          fontSize: 11,
          attributionLogo: true,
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
        timeScale: { borderColor: palette.axis, rightOffset: 2, fixLeftEdge: true, minBarSpacing: 2, timeVisible: false },
        handleScroll: { mouseWheel: false, vertTouchDrag: false },
        handleScale: { mouseWheel: true, pinch: true },
        kineticScroll: { mouse: false, touch: true },
      });
      const main = instance;
      const priceFormat = { type: "price" as const, precision: priceDecimals, minMove: 10 ** -priceDecimals };
      const primary = showOhlc
        ? main.addSeries(CandlestickSeries, {
            upColor: palette.rise, downColor: palette.fall,
            wickUpColor: palette.rise, wickDownColor: palette.fall,
            borderVisible: false, priceFormat,
          })
        : mode === "close"
          ? main.addSeries(AreaSeries, {
              lineColor: palette.primary, topColor: palette.fill, bottomColor: palette.surface,
              lineWidth: 2, priceFormat,
            })
          : main.addSeries(LineSeries, {
              color: palette.primary, lineWidth: 2,
              priceFormat: mode === "momentum"
                ? { type: "custom", minMove: 0.0001, formatter: formatMarketPercent }
                : priceFormat,
            });
      if (primary.seriesType() === "Candlestick") {
        primary.setData(points.map(marketCandle));
      } else {
        primary.setData(points.map((row) => marketLine(row, field)));
      }
      if (mode === "rsi") primary.priceScale().setVisibleRange({ from: 0, to: 100 });
      for (const [visible, value, color] of [
        [showMa5, "sma_5", palette.primary], [showMa20, "sma_20", palette.average],
      ] as const) {
        if (visible) {
          main.addSeries(LineSeries, {
            color, lineWidth: 1, priceFormat, priceLineVisible: false,
            lastValueVisible: false, crosshairMarkerVisible: false,
          }).setData(points.map((row) => marketLine(row, value)));
        }
      }
      if (showVolume) {
        const volume = main.addSeries(HistogramSeries, {
          priceFormat: { type: "custom", minMove: 1, formatter: volumeCompact.format },
          priceLineVisible: false, lastValueVisible: false,
        }, 1);
        volume.setData(points.map((row) => marketVolume(row, palette.rise, palette.fall, palette.neutral)));
        volume.priceScale().applyOptions({ scaleMargins: { top: 0.2, bottom: 0 } });
        main.panes()[1]?.setStretchFactor(0.25);
      }
      addMarketTrendSeries(main, points, trendPlots, {
        startPane: showVolume ? 2 : 1, priceFormat, axis: palette.axis, rise: palette.rise, fall: palette.fall,
      });
      onMove = ({ logical, time }) => {
        if (time === undefined || logical === undefined) {
          setActiveIndex(undefined);
          return;
        }
        setActiveIndex(Math.max(0, Math.min(points.length - 1, Math.round(logical))));
      };
      main.subscribeCrosshairMove(onMove);
      const previousView = viewState.current;
      if (previousView?.points.length === points.length &&
        previousView?.points[0]?.trade_date === points[0]?.trade_date &&
        previousView?.points.at(-1)?.trade_date === points.at(-1)?.trade_date) {
        main.timeScale().setVisibleLogicalRange(previousView.range);
      } else {
        main.timeScale().fitContent();
      }
      moveCrosshair.current = (index) => {
        const row = points[index];
        const scale = main.timeScale();
        const range = scale.getVisibleLogicalRange();
        if (range && (index < range.from || index > range.to)) {
          const offset = index < range.from ? index - range.from : index - range.to;
          scale.setVisibleLogicalRange({ from: range.from + offset, to: range.to + offset });
        }
        const value = row[field];
        if (finiteMarketValue(value)) main.setCrosshairPosition(value, row.trade_date, primary);
        else main.clearCrosshairPosition();
      };
      chart.current = main;
    } catch {
      instance?.remove();
      instance = undefined;
      setFailed(true);
    }
    return () => {
      if (instance) {
        const range = instance.timeScale().getVisibleLogicalRange();
        if (range) viewState.current = { points, range };
        if (onMove) instance.unsubscribeCrosshairMove(onMove);
        instance.remove();
      }
      chart.current = null;
      moveCrosshair.current = null;
    };
  }, [points, mode, field, showOhlc, showVolume, showMa5, showMa20, canPlot, priceDecimals, trendPlots]);

  const selected = points[activeIndex ?? points.length - 1];
  const change = selected?.return_ratio ?? marketChange(selected?.close ?? null, selected?.previous_close ?? null);
  const number = (value: number | null | undefined, formatter = price) => finiteMarketValue(value) ? formatter.format(value) : "—";

  function zoom(factor: number) {
    const scale = chart.current?.timeScale();
    const range = scale?.getVisibleLogicalRange();
    if (!scale || !range) return;
    const width = Math.min(points.length + 2, Math.max(Math.min(6, points.length), (range.to - range.from) * factor));
    const end = Math.max(width - 1, Math.min(points.length + 1, range.to));
    scale.setVisibleLogicalRange({ from: end - width, to: end });
  }

  function chooseDate(event: KeyboardEvent<HTMLDivElement>) {
    if (event.target !== event.currentTarget || !moveCrosshair.current) return;
    const index = activeIndex ?? points.length - 1;
    const keys: Record<string, number> = {
      ArrowLeft: Math.max(0, index - 1), ArrowRight: Math.min(points.length - 1, index + 1),
      Home: 0, End: points.length - 1,
    };
    const next = keys[event.key];
    if (next === undefined) return;
    event.preventDefault();
    moveCrosshair.current(next);
    setActiveIndex(next);
    setKeyboardDate(`${points[next].trade_date} ${mode === "momentum" ? formatMarketPercent(points[next][field] ?? null) : number(points[next][field])}`);
  }

  return (
    <Card className="min-w-0 overflow-hidden shadow-none">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-3 py-2">
        {onModeChange ? (
          <div className="flex items-center gap-1" role="group" aria-label="图形类型">
            {(["price", "close"] as const).map((view) => (
              <Button key={view} variant={mode === view ? "secondary" : "ghost"} size="sm"
                disabled={view === "price" && !candleAvailable}
                aria-pressed={mode === view} onClick={() => onModeChange(view)}>{closeView[view]}</Button>
            ))}
          </div>
        ) : <span className="text-sm font-medium">{closeView[mode]}</span>}
        <div className="flex flex-wrap items-center gap-1" role="group" aria-label="图表工具">
          {trends && onTrendChange ? <MarketTrendControls settings={trends} onChange={onTrendChange} /> : null}
          <Button variant="ghost" size="icon" className="size-8" disabled={failed || !canPlot || points.length < 2}
            aria-label="放大图表" title="放大" onClick={() => zoom(0.72)}><Plus aria-hidden="true" /></Button>
          <Button variant="ghost" size="icon" className="size-8" disabled={failed || !canPlot || points.length < 2}
            aria-label="缩小图表" title="缩小" onClick={() => zoom(1.4)}><Minus aria-hidden="true" /></Button>
          <Button variant="ghost" size="icon" className="size-8" disabled={failed || !canPlot}
            aria-label="显示完整区间" title="显示完整区间" onClick={() => {
              chart.current?.timeScale().fitContent();
            }}><Maximize aria-hidden="true" /></Button>
        </div>
      </div>
      {selected && canPlot ? (
        <dl aria-label="所选交易日行情" className="flex flex-wrap items-center gap-x-4 gap-y-1 px-3 pt-2.5 text-xs tabular-nums">
          <div className="font-semibold"><dt className="sr-only">交易日</dt><dd data-market-chart-date>{selected.trade_date}</dd></div>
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
          {showVolume ? <ChartValue label={volumeUnit ? `量（${volumeUnit}）` : "量"} value={number(selected.volume, volumeCompact)} /> : null}
          {showMa5 ? <ChartValue label="MA5" value={number(selected.sma_5)} className="text-primary" /> : null}
          {showMa20 ? <ChartValue label="MA20" value={number(selected.sma_20)} className="text-warning" /> : null}
        </dl>
      ) : null}
      {selected && trends ? <MarketTrendReadout row={selected} plots={trendPlots} formatPrice={price.format} /> : null}
      <span id={helpId} className="sr-only">使用左右方向键查看相邻交易日，按 Home 或 End 跳到首日或末日。</span>
      <span role="status" className="sr-only">{keyboardDate}</span>
      {canPlot ? (
        <div ref={element} role="region" aria-label={`${closeView[mode]}行情图表`} aria-describedby={helpId}
          tabIndex={failed ? -1 : 0} onKeyDown={chooseDate}
          className={cn("relative w-full min-w-0 outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring",
            !isPriceView ? "h-56" : extraTrendPanes === 3 ? "h-[38rem] sm:h-[45rem]" :
              extraTrendPanes === 2 ? "h-[32rem] sm:h-[39rem]" :
              extraTrendPanes === 1 ? "h-[26rem] sm:h-[33rem]" : "h-[21rem] sm:h-[27rem]",
            failed && "hidden")} />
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

function ChartValue({ label, value, className }: { label: string; value: string; className?: string }) {
  return <div className="flex gap-1.5"><dt className="text-muted-foreground">{label}</dt><dd className={cn("font-medium", className)}>{value}</dd></div>;
}
