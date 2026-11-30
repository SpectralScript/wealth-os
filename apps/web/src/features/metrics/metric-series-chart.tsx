"use client";

import { BarChart, LineChart, ScatterChart } from "echarts/charts";
import { AxisPointerComponent, DataZoomComponent, GridComponent, LegendScrollComponent, MarkAreaComponent, MarkLineComponent, TooltipComponent } from "echarts/components";
import { init, use as register, type EChartsCoreOption } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";

import { SkipForward } from "lucide-react";

import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/feedback-state";
import { echartsThemeColor } from "@/lib/echarts-theme";

import type { ChartDateRange } from "./chart-date-range";
import { useIndicatorPrefetch, type IndicatorHistoryControls } from "./indicator-timeline";
import { chartCategoryDates, chartDayTime, observedChartRange } from "./metric-chart-axis";
import { useTimeChartViewport } from "./use-time-chart-viewport";
import { formatHistoryValue, historyUnits, type MetricPlotSeries } from "./metric-series";

register([BarChart, LineChart, ScatterChart, AxisPointerComponent, DataZoomComponent, GridComponent, LegendScrollComponent, MarkAreaComponent, MarkLineComponent, TooltipComponent, SVGRenderer]);

const palette = ["--primary", "--chart-2", "--chart-3", "--chart-4", "--chart-5"];
const axisKey = (plot: MetricPlotSeries) => `${plot.unit}:${plot.unitLabel ?? ""}`;

export type MetricChartBand = ChartDateRange & { color: string; label?: string };
type ChartData = { plots: readonly MetricPlotSeries[]; range: ChartDateRange; bands?: readonly MetricChartBand[] };
type DragGesture = { pointer: number; x: number; overview: boolean; requested: boolean };

export function MetricSeriesChart({ label, plots: nextPlots, range: nextRange, bands: nextBands, history, reference, highlight, onDate, compact = false, tradingSessions = false }: {
  label: string;
  plots: readonly MetricPlotSeries[];
  range: ChartDateRange;
  history?: IndicatorHistoryControls;
  reference?: { value: number; label?: string };
  highlight?: ChartDateRange;
  bands?: readonly MetricChartBand[];
  compact?: boolean;
  tradingSessions?: boolean;
  onDate?: (date: string) => void;
}) {
  const element = useRef<HTMLDivElement>(null);
  const chartRef = useRef<ReturnType<typeof init> | undefined>(undefined);
  const plotted = useRef<{ signature: string; layout: string; chart: ReturnType<typeof init> } | undefined>(undefined);
  const [held, setHeld] = useState<ChartData>();
  const gesture = useRef<DragGesture | undefined>(undefined);
  const releaseFrame = useRef<number | undefined>(undefined);
  const [failed, setFailed] = useState(false);
  const helpId = useId();
  const dateListener = useRef(onDate);
  dateListener.current = onDate;
  const mayLoadOlder = Boolean(history?.hasMore || history?.pending || history?.failed);
  const observedRange = useMemo(() => observedChartRange(nextPlots, nextRange, mayLoadOlder),
    [nextPlots, nextRange, mayLoadOlder]);
  const stillReadable = held?.plots.every((plot) => !plot.points.length
    || nextPlots.some((next) => next.id === plot.id && next.points.length));
  const { plots: sourcePlots, range, bands } = stillReadable && held?.range.end === nextRange.end
    ? held : { plots: nextPlots, range: observedRange, bands: nextBands };
  const plots = useMemo(() => sourcePlots.map((plot) => ({
    ...plot, points: plot.points.filter(([day]) => day >= range.start && day <= range.end),
  })), [sourcePlots, range.start, range.end]);
  const categories = useMemo(() => chartCategoryDates(plots, range, tradingSessions), [plots, range, tradingSessions]);
  const loadOlder = useCallback(() => {
    if (gesture.current?.requested) return;
    if (gesture.current) gesture.current.requested = true;
    history?.loadOlder();
  }, [history]);
  const { min, max, dates, dateAtAxis, handleZoom, navigate, zoomOptions, requestOlderAtEdge } =
    useTimeChartViewport(range, categories, history ? { ...history, loadOlder } : undefined);
  useIndicatorPrefetch(history);
  const units = [...new Set(plots.map(axisKey))];
  const panelCount = Math.max(1, units.length);
  const plotHeight = units.length > 1 ? 156 : compact ? 184 : 253;
  const height = 96 + panelCount * plotHeight;
  const hasVisibleData = plots.some((plot) => plot.points.some(([day, value]) =>
    day >= dates.start && day <= dates.end && value != null && Number.isFinite(value)));

  function beginDrag(event: ReactPointerEvent<HTMLDivElement>) {
    if (!event.isPrimary || event.button !== 0 || gesture.current) return;
    if (releaseFrame.current !== undefined) cancelAnimationFrame(releaseFrame.current);
    gesture.current = {
      pointer: event.pointerId, x: event.clientX, requested: false,
      overview: event.clientY >= event.currentTarget.getBoundingClientRect().bottom - 36,
    };
    setHeld({ plots: sourcePlots, range, bands });
  }

  useEffect(() => {
    function finishDrag(event?: PointerEvent) {
      const current = gesture.current;
      if (!current || (event && current.pointer !== event.pointerId)) return;
      if (event?.type === "pointerup") {
        const displacement = event.clientX - current.x;
        if (current.overview ? displacement < -10 : displacement > 10) requestOlderAtEdge();
      }
      gesture.current = undefined;
      // 保留当前绘图模型直到浏览器完成本次手势，尤其是底部滑块的最后一次定位。
      releaseFrame.current = requestAnimationFrame(() => {
        releaseFrame.current = undefined;
        if (!gesture.current) setHeld(undefined);
      });
    }
    const blur = () => finishDrag();
    window.addEventListener("pointerup", finishDrag, true);
    window.addEventListener("pointercancel", finishDrag, true);
    window.addEventListener("blur", blur);
    return () => {
      window.removeEventListener("pointerup", finishDrag, true);
      window.removeEventListener("pointercancel", finishDrag, true);
      window.removeEventListener("blur", blur);
      if (releaseFrame.current !== undefined) cancelAnimationFrame(releaseFrame.current);
    };
  }, [requestOlderAtEdge]);

  useLayoutEffect(() => {
    const node = element.current;
    if (!node || navigator.userAgent.includes("jsdom")) return;
    let chart: ReturnType<typeof init>;
    try {
      chart = init(node, undefined, { renderer: "svg" });
    } catch {
      setFailed(true);
      return;
    }
    chartRef.current = chart;
    chart.on("datazoom", handleZoom);
    chart.on("updateAxisPointer", (event) => {
      const value = (event as { axesInfo?: { value?: number | string }[] }).axesInfo?.[0]?.value;
      const day = value == null ? undefined : dateAtAxis(value);
      if (day) dateListener.current?.(day);
    });
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(node);
    return () => {
      observer.disconnect();
      chart.dispose();
      chartRef.current = undefined;
    };
  }, [dateAtAxis, handleZoom]);

  useLayoutEffect(() => {
    const chart = chartRef.current;
    const node = element.current;
    if (!chart || !node) return;
    const seriesStyle = plots.map(({ id, name, unit, unitLabel, color, colorNegative, bounds, chart }) =>
      [id, name, unit, unitLabel, color, colorNegative, bounds, chart]);
    const layout = JSON.stringify([seriesStyle, Boolean(categories.length), plotHeight, reference, highlight]);
    const signature = JSON.stringify([layout, plots.map(({ points }) => points), categories, min, max, range.end, bands]);
    if (plotted.current?.chart === chart && plotted.current.signature === signature) return;
    const selection = chart.getOption()?.legend as { selected?: Record<string, boolean> }[] | undefined;
    const split = [...new Set(plots.map(axisKey))];
    const style = getComputedStyle(node);
    const color = (token: string) => echartsThemeColor(style, token);
    const panels = split.length ? split : [""];
    const axes = panels.map((_, index) => index);
    const gridTop = plots.length > 1 ? 60 : 42;
    const xValue = categories.length ? (day: string) => day : chartDayTime;
    const areaData = [
      ...(highlight ? [[{ xAxis: xValue(highlight.start) }, { xAxis: xValue(highlight.end) }]] : []),
      ...(bands ?? []).map((band) => [
        {
          xAxis: categories.length ? band.start : chartDayTime(band.start) - 43_200_000,
          name: band.label,
          itemStyle: { color: color(band.color), opacity: 0.18 },
          label: { show: Boolean(band.label), position: "insideTop", color: color("--foreground"), fontSize: 10 },
        },
        { xAxis: categories.length ? band.end : chartDayTime(band.end) + 43_200_000 },
      ]),
    ];
    const option: EChartsCoreOption = {
      useUTC: true,
      animation: false,
      color: palette.map(color),
      textStyle: { color: color("--muted-foreground"), fontFamily: style.fontFamily },
      grid: panels.map((_, index) => ({ left: 68, right: 16, top: gridTop + index * plotHeight, height: plotHeight - 36 })),
      legend: plots.length > 1 ? { type: "scroll", top: 2, left: 8, right: 10, selected: selection?.[0]?.selected,
        textStyle: { color: color("--muted-foreground") } } : undefined,
      axisPointer: { link: [{ xAxisIndex: "all" }] },
      dataZoom: zoomOptions(axes),
      tooltip: {
        trigger: "axis", renderMode: "richText", confine: true, axisPointer: { type: "line" },
      },
      xAxis: panels.map((_, index) => ({
        ...(categories.length ? { type: "category", data: categories, boundaryGap: true } : { type: "time", min, max }),
        gridIndex: index, axisTick: { show: false },
        axisLabel: {
          show: index === panels.length - 1, hideOverlap: true,
          formatter: categories.length ? (day: string) => day.slice(5) : undefined,
        },
      })),
      yAxis: panels.map((key, index) => {
        const group = plots.filter((plot) => axisKey(plot) === key);
        const [first] = group;
        if (!first) return { type: "value", gridIndex: index, show: false };
        const bounds = group.every((plot) => plot.bounds?.[0] === first.bounds?.[0] && plot.bounds?.[1] === first.bounds?.[1]) ? first.bounds : undefined;
        return {
          type: "value", gridIndex: index, name: first.unitLabel ?? historyUnits[first.unit], splitNumber: 3, min: bounds?.[0], max: bounds?.[1],
          scale: !group.some((plot) => plot.chart === "bar"),
          ...(reference && split.length === 1 ? {
            min: (extent: { min: number }) => Math.min(extent.min, reference.value),
            max: (extent: { max: number }) => Math.max(extent.max, reference.value),
          } : {}), inverse: first.unit === "rank",
          minInterval: first.unit === "rank" || first.unit === "count" ? 1 : undefined,
          axisLabel: { formatter: (value: number) => formatHistoryValue(value, first.unit, true) },
          splitLine: { lineStyle: { color: color("--border") } },
        };
      }),
      series: plots.map((plot, index) => {
        const axis = split.indexOf(axisKey(plot));
        const chartType = plot.chart === "bar" ? "bar" : plot.chart === "points" ? "scatter" : "line";
        const values = categories.length ? new Map(plot.points) : undefined;
        const points = values ? categories.map((day): [string, number | null] => [day, values.get(day) ?? null]) : plot.points;
        return {
          id: plot.id, name: plot.name, type: chartType, xAxisIndex: axis, yAxisIndex: axis,
          itemStyle: plot.color ? { color: color(plot.color) } : undefined,
          data: points.map(([day, value]) => plot.colorNegative && value != null && value < 0
            ? { value: [xValue(day), value], itemStyle: { color: color(plot.colorNegative) } }
            : [xValue(day), value]),
          markArea: (highlight || bands) && index === 0 ? {
            silent: true, label: { show: Boolean(highlight) }, itemStyle: { color: color("--primary"), opacity: 0.12 },
            data: areaData,
          } : undefined,
          markLine: reference && index === 0 ? {
            silent: true, symbol: "none", label: { show: Boolean(reference.label), color: color("--muted-foreground") },
            lineStyle: { color: color("--muted-foreground"), type: "dashed" },
            data: [{ yAxis: reference.value, name: reference.label, label: { formatter: "{b}" } }],
          } : undefined,
          tooltip: { valueFormatter: (value: unknown) => {
            const number: unknown = Array.isArray(value) ? value[1] : value;
            return typeof number === "number" ? formatHistoryValue(number, plot.unit) : "—";
          } },
          ...(chartType === "line" ? {
            connectNulls: false, showSymbol: plot.points.filter(([, value]) => value != null).length < 12, symbolSize: 5,
            step: plot.chart === "step" ? "end" : false, lineStyle: { width: 2, type: index % 2 ? "dashed" : "solid" },
            areaStyle: plot.chart === "area" ? { opacity: 0.12 } : undefined,
          } : chartType === "bar" ? { barMaxWidth: 18 } : { symbol: index % 2 ? "diamond" : "circle", symbolSize: 7 }),
        };
      }),
    };
    try {
      if (plotted.current?.chart === chart && plotted.current.layout === layout) {
        chart.setOption({ xAxis: option.xAxis, series: option.series, dataZoom: option.dataZoom }, { silent: true });
      } else {
        chart.setOption(option, { notMerge: true, silent: true });
      }
      plotted.current = { signature, layout, chart };
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, [plots, categories, min, max, range.end, plotHeight, zoomOptions, reference, highlight, bands]);

  return <>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
        <span className="tabular-nums" aria-label="当前可见日期">{dates.start} 至 {dates.end}</span>
        <span className="hidden sm:inline">拖动浏览 · 滚轮缩放</span>
      </div>
      <div className="flex flex-wrap items-center gap-1">
        <Button type="button" variant="ghost" size="icon" aria-label="回到最新数据" title="回到最新数据" disabled={failed}
          onClick={() => navigate(chartRef.current, "End")}><SkipForward aria-hidden="true" /></Button>
      </div>
    </div>
    <span id={helpId} className="sr-only">水平拖动或按左右方向键浏览历史，使用鼠标滚轮缩放，按 End 回到最新数据。</span>
    <div ref={element} role="region" aria-label={label} aria-describedby={helpId} tabIndex={failed ? -1 : 0}
      onPointerDownCapture={beginDrag}
      onKeyDown={(event) => {
        if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key) || event.target !== event.currentTarget) return;
        event.preventDefault();
        navigate(chartRef.current, event.key);
      }}
      className="w-full min-w-0 overflow-hidden focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring" hidden={failed} style={{ height }} />
    {history || !hasVisibleData ? <div className="flex min-h-7 flex-wrap items-center gap-2 text-xs text-muted-foreground">
      {history?.pending ? <span role="status">正在加载历史数据…</span>
        : history?.failed && history.retry ? <Button type="button" variant="ghost" size="sm" className="h-7" onClick={history.retry}>重试历史数据</Button>
          : !hasVisibleData ? <span>当前可见区间暂无有效数据</span> : null}
    </div> : null}
    {failed ? <EmptyState title="图表暂不可用">可在日期与数值中查看原始记录。</EmptyState> : null}
  </>;
}
