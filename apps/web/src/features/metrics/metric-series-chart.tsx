"use client";

import { BarChart, LineChart, ScatterChart } from "echarts/charts";
import { AxisPointerComponent, DataZoomComponent, GridComponent, MarkAreaComponent, MarkLineComponent, MarkPointComponent, TooltipComponent } from "echarts/components";
import { init, use as register, type EChartsCoreOption } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";

import { ChartNoAxesColumn, GitCompareArrows, SkipForward } from "lucide-react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/feedback-state";
import { echartsThemeColor, financialTooltip } from "@/lib/echarts-theme";

import { chartPeriods, windowStats } from "./chart-window";
import { comparisonDays, MetricComparison } from "./metric-comparison";
import { MetricWindowSummary } from "./metric-window-summary";
import type { ChartDateRange } from "./chart-date-range";
import { useIndicatorPrefetch, type IndicatorHistoryControls } from "./indicator-timeline";
import { chartCategoryDates, chartDayTime, observedChartRange } from "./metric-chart-axis";
import { useTimeChartViewport } from "./use-time-chart-viewport";
import { formatHistoryValue, historyUnits, type MetricPlotSeries } from "./metric-series";

register([BarChart, LineChart, ScatterChart, AxisPointerComponent, DataZoomComponent, GridComponent, MarkAreaComponent, MarkLineComponent, MarkPointComponent, TooltipComponent, SVGRenderer]);

const palette = ["--primary", "--chart-2", "--chart-3", "--chart-4", "--chart-5"];
const axisKey = (plot: MetricPlotSeries) => `${plot.unit}:${plot.unitLabel ?? ""}`;

export type MetricChartBand = ChartDateRange & { color: string; label?: string };
type ChartData = { plots: readonly MetricPlotSeries[]; range: ChartDateRange; bands?: readonly MetricChartBand[] };
type DragGesture = { pointer: number; x: number; overview: boolean; requested: boolean };

export function MetricSeriesChart({ label, plots: nextPlots, range: nextRange, bands: nextBands, history, reference, highlight, onDate, onDateClick, fullRange = false, compact = false, tradingSessions = false }: {
  label: string;
  plots: readonly MetricPlotSeries[];
  range: ChartDateRange;
  history?: IndicatorHistoryControls;
  reference?: { value: number; label?: string };
  highlight?: ChartDateRange;
  bands?: readonly MetricChartBand[];
  fullRange?: boolean;
  compact?: boolean;
  tradingSessions?: boolean;
  /** 十字光标联动，仅用于预览。 */
  onDate?: (date: string) => void;
  /** 仅在用户点击绘图区时触发，不响应悬停和缩放。 */
  onDateClick?: (date: string) => void;
}) {
  const element = useRef<HTMLDivElement>(null);
  const chartRef = useRef<ReturnType<typeof init> | undefined>(undefined);
  const plotted = useRef<{ signature: string; layout: string; chart: ReturnType<typeof init> } | undefined>(undefined);
  const [held, setHeld] = useState<ChartData>();
  const gesture = useRef<DragGesture | undefined>(undefined);
  const releaseFrame = useRef<number | undefined>(undefined);
  const [failed, setFailed] = useState(false);
  const helpId = useId();
  const summaryId = useId();
  const [summary, setSummary] = useState(false);
  const compareId = useId();
  const [compare, setCompare] = useState(false);
  const [selection, setSelection] = useState<ChartDateRange>();
  const [hidden, setHidden] = useState<string[]>([]);
  const dateListener = useRef(onDate);
  dateListener.current = onDate;
  const mayLoadOlder = Boolean(history?.hasMore || history?.pending || history?.failed);
  const observedRange = useMemo(() => observedChartRange(nextPlots, nextRange, mayLoadOlder),
    [nextPlots, nextRange, mayLoadOlder]);
  const stillReadable = held?.plots.every((plot) => !plot.points.length
    || nextPlots.some((next) => next.id === plot.id && next.points.length));
  const { plots: sourcePlots, range, bands } = stillReadable && held?.range.end === nextRange.end
    ? held : { plots: nextPlots, range: observedRange, bands: nextBands };
  const series = useMemo(() => sourcePlots.map((plot, index) => ({
    ...plot,
    color: plot.color ?? palette[index % palette.length],
    dashed: index % 2 === 1 && sourcePlots.some((other, i) => i < index && axisKey(other) === axisKey(plot)),
    points: plot.points.filter(([day]) => day >= range.start && day <= range.end),
  })), [sourcePlots, range.start, range.end]);
  const plots = useMemo(() => {
    const selected = series.filter((plot) => !hidden.includes(plot.id));
    return selected.length ? selected : series;
  }, [series, hidden]);
  // 隐藏序列不改变交易日索引，防止缩放窗口或标注跟着移位。
  const categories = useMemo(() => chartCategoryDates(series, range, tradingSessions), [series, range, tradingSessions]);
  const visibleReference = plots[0]?.id === series[0]?.id ? reference : undefined;
  const loadOlder = useCallback(() => {
    if (gesture.current?.requested) return;
    if (gesture.current) gesture.current.requested = true;
    history?.loadOlder();
  }, [history]);
  const { min, max, dates, selectRange, dateAtAxis, handleZoom, navigate, zoomOptions, requestOlderAtEdge } =
    useTimeChartViewport(range, categories, history ? { ...history, loadOlder } : undefined, fullRange);
  useIndicatorPrefetch(history);
  const days = useMemo(() => compare ? comparisonDays(plots, { start: dates.start, end: dates.end }) : [], [compare, plots, dates.start, dates.end]);
  const pair = useMemo(() => {
    if (!days.length) return undefined;
    const end = days[days.length - 1];
    return selection && selection.start >= days[0] && selection.end <= end
      ? selection : { start: days[0], end };
  }, [days, selection]);
  const periods = chartPeriods(range);
  const activePeriod = dates.end === (categories.at(-1) ?? range.end)
    ? periods.find((item) => item.start === dates.start) ?? (categories.length ? periods.find((item) => categories.find((day) => day >= item.start) === dates.start) : undefined)
    : undefined;
  const units = [...new Set(plots.map(axisKey))];
  const panelCount = Math.max(1, units.length);
  const plotHeight = units.length > 1 ? compact ? 156 : 190 : compact ? 184 : 253;
  const height = 68 + panelCount * plotHeight;
  const stats = useMemo(() => new Map(plots.map(plot => [plot.id,
    windowStats(plot.points, { start: dates.start, end: dates.end })])), [plots, dates.start, dates.end]);
  const hasVisibleData = plots.some(plot => stats.get(plot.id)?.count);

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
    if (!chart || !onDateClick) return;
    const renderer = chart.getZr();
    function selectDay({ offsetX, offsetY }: { offsetX: number; offsetY: number }) {
      if (!chart) return;
      for (let gridIndex = 0; gridIndex < panelCount; gridIndex++) {
        if (!chart.containPixel({ gridIndex }, [offsetX, offsetY])) continue;
        const position = chart.convertFromPixel({ xAxisIndex: gridIndex }, offsetX);
        const day = typeof position === "number" ? dateAtAxis(position) : undefined;
        if (day) onDateClick?.(day);
        return;
      }
    }
    renderer.on("click", selectDay);
    return () => { renderer.off("click", selectDay); };
  }, [dateAtAxis, handleZoom, onDateClick, panelCount]);

  useLayoutEffect(() => {
    const chart = chartRef.current;
    const node = element.current;
    if (!chart || !node) return;
    const seriesStyle = plots.map(({ id, name, unit, unitLabel, color, colorNegative, bounds, underwater, dashed, chart }) =>
      [id, name, unit, unitLabel, color, colorNegative, bounds, underwater, dashed, chart]);
    const layout = JSON.stringify([fullRange, seriesStyle, Boolean(categories.length), plotHeight, visibleReference, highlight, pair]);
    const signature = JSON.stringify([layout, plots.map(({ points }) => points), categories, min, max, range.end, bands]);
    if (plotted.current?.chart === chart && plotted.current.signature === signature) return;
    const split = [...new Set(plots.map(axisKey))];
    const style = getComputedStyle(node);
    const color = (token: string) => echartsThemeColor(style, token);
    const panels = split.length ? split : [""];
    const axes = panels.map((_, index) => index);
    const gridTop = 32;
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
      axisPointer: { link: [{ xAxisIndex: "all" }] },
      dataZoom: zoomOptions(axes),
      tooltip: {
        ...financialTooltip(style), trigger: "axis",
      },
      xAxis: panels.map((_, index) => ({
        ...(categories.length ? { type: "category", data: categories, boundaryGap: true } : { type: "time", min, max }),
        gridIndex: index, axisTick: { show: false }, axisLine: { lineStyle: { color: color("--border") } },
        axisLabel: {
          show: index === panels.length - 1, hideOverlap: true, color: color("--muted-foreground"),
          formatter: categories.length ? (day: string) => categories[0]?.slice(0, 4) !== categories.at(-1)?.slice(0, 4) ? day : day.slice(5) : undefined,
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
          ...(group.every((plot) => plot.underwater) ? {
            min: (extent: { min: number }) => extent.min < 0 ? extent.min : -0.01, max: 0,
          } : {}),
          ...(visibleReference && split.length === 1 ? {
            min: (extent: { min: number }) => Math.min(extent.min, visibleReference.value),
            max: (extent: { max: number }) => Math.max(extent.max, visibleReference.value),
          } : {}), inverse: first.unit === "rank",
          minInterval: first.unit === "rank" || first.unit === "count" ? 1 : undefined,
          axisLabel: { color: color("--muted-foreground"), formatter: (value: number) => formatHistoryValue(value, first.unit, true) },
          splitLine: { lineStyle: { color: color("--border"), type: "dashed" } },
        };
      }),
      series: plots.map((plot, index) => {
        const axis = split.indexOf(axisKey(plot));
        const chartType = plot.chart === "bar" ? "bar" : plot.chart === "points" ? "scatter" : "line";
        const values = categories.length ? new Map(plot.points) : undefined;
        const points = values ? categories.map((day): [string, number | null] => [day, values.get(day) ?? null]) : plot.points;
        const { low, last } = stats.get(plot.id)!;
        const marker = plot.underwater && low && low[1] < 0 ? low : last;
        const guides = [];
        if (index === 0 && visibleReference) guides.push({
          yAxis: visibleReference.value, name: visibleReference.label,
          label: { show: Boolean(visibleReference.label), formatter: "{b}", position: "insideEndTop" },
        });
        if (pair && plots.findIndex(item => axisKey(item) === axisKey(plot)) === index) {
          for (const day of new Set([pair.start, pair.end])) {
            if (categories.length && !categories.includes(day)) continue;
            guides.push({ xAxis: xValue(day), lineStyle: {
              color: color(day === pair.start ? "--primary" : "--chart-3"), type: "dashed", width: 1.5,
            } });
          }
        }
        return {
          id: plot.id, name: plot.name, type: chartType, xAxisIndex: axis, yAxisIndex: axis,
          itemStyle: { color: color(plot.color) },
          data: points.map(([day, value]) => plot.colorNegative && value != null && value < 0
            ? { value: [xValue(day), value], itemStyle: { color: color(plot.colorNegative) } }
            : [xValue(day), value]),
          markPoint: chartType === "line" ? {
            silent: true, symbol: plot.underwater ? "diamond" : "circle", symbolSize: plot.underwater ? 10 : 7,
            itemStyle: { color: color(plot.color), borderColor: color("--card"), borderWidth: 1.5 },
            label: { show: false }, data: marker ? [{ coord: [xValue(marker[0]), marker[1]] }] : [],
          } : undefined,
          markArea: (highlight || bands) && index === 0 ? {
            silent: true, label: { show: Boolean(highlight) }, itemStyle: { color: color("--primary"), opacity: 0.12 },
            data: areaData,
          } : undefined,
          markLine: guides.length ? {
            silent: true, symbol: "none", label: { show: false, color: color("--muted-foreground") },
            lineStyle: { color: color("--muted-foreground"), type: "dashed" }, data: guides,
          } : undefined,
          tooltip: { valueFormatter: (value: unknown) => {
            const number: unknown = Array.isArray(value) ? value[1] : value;
            return typeof number === "number" ? formatHistoryValue(number, plot.unit) : "—";
          } },
          ...(chartType === "line" ? {
            connectNulls: false, showSymbol: plot.points.filter(([, value]) => value != null).length < 12, symbolSize: 5,
            step: plot.chart === "step" ? "end" : false, lineStyle: { width: plot.chart === "area" ? 1.5 : 2, type: plot.dashed ? "dashed" : "solid" },
            areaStyle: plot.chart === "area" ? { opacity: 0.16 } : undefined,
            emphasis: { focus: "series", lineStyle: { width: 2.5 } },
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
  }, [plots, categories, min, max, range.end, plotHeight, zoomOptions, visibleReference, highlight, bands, fullRange, pair, stats]);

  return <>
    <InlineGroup justify="between" className="gap-y-1">
      <div className="contents text-xs text-muted-foreground">
        <span className="tabular-nums" aria-label="当前可见日期">{dates.start} 至 {dates.end}</span>
        {periods.length > 1 && (
          <div role="group" aria-label="已加载数据的显示区间" className="flex flex-wrap gap-0.5 max-sm:order-last max-sm:w-full">
            {periods.map((item) => (
              <Button key={item.label} size="sm" variant={activePeriod === item ? "secondary" : "ghost"}
                type="button" aria-pressed={activePeriod === item} disabled={failed}
                className="h-8 px-2 text-xs aria-pressed:text-primary"
                onClick={() => selectRange(chartRef.current, item.start)}>{item.label}</Button>
            ))}
          </div>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-1">
        <Button type="button" variant={compare ? "secondary" : "ghost"} size="sm" className="h-8 gap-1 px-2 text-xs"
          aria-expanded={compare} aria-controls={compareId} onClick={() => { setSelection(undefined); setCompare(!compare); }}>
          <GitCompareArrows aria-hidden />两日对照
        </Button>
        <Button type="button" variant={summary ? "secondary" : "ghost"} size="sm" className="h-8 gap-1 px-2 text-xs"
          aria-expanded={summary} aria-controls={summaryId} onClick={() => setSummary(!summary)}>
          <ChartNoAxesColumn aria-hidden />区间统计
        </Button>
        <Button type="button" variant="ghost" size="icon" aria-label="回到最新数据" title="回到最新数据" disabled={failed}
          onClick={() => navigate(chartRef.current, "End")}><SkipForward aria-hidden="true" /></Button>
      </div>
    </InlineGroup>
    {series.length > 0 && (
      <div className="flex max-h-28 min-w-0 flex-wrap gap-1 overflow-y-auto py-1 max-sm:max-h-44" role="group" aria-label="显示序列">
        {series.map((plot) => {
          const selected = plots.includes(plot);
          const observation = stats.get(plot.id);
          const lowest = plot.underwater && observation?.low && observation.low[1] < 0;
          const reading = lowest ? observation?.low : observation?.last;
          const unit = plot.unit === "points" ? " 个百分点" : plot.unit === "money" || plot.unit === "price" ? " 元" : "";
          const value = selected && <span aria-hidden className="shrink-0 font-semibold tabular-nums">
            {lowest ? "谷底 " : ""}{formatHistoryValue(reading?.[1], plot.unit)}{reading && unit}
            {reading && reading[0] !== dates.end && <span className="ml-1 font-normal text-muted-foreground">{reading[0]}</span>}
          </span>;
          const name = <span className="min-w-0 truncate">{plot.name}</span>;
          const swatch = <span aria-hidden className="w-4 shrink-0 border-t-[3px]" style={{
            borderColor: selected ? `hsl(var(${plot.color}))` : "currentColor",
            borderStyle: plot.dashed && plot.chart !== "bar" ? "dashed" : "solid",
          }} />;
          if (series.length === 1) return <span key={plot.id} className="flex min-w-0 items-center gap-2 px-1 text-xs">
            {swatch}{name}{value}
          </span>;
          return (
            <Button key={plot.id} type="button" variant="ghost" size="sm" aria-pressed={selected}
              aria-disabled={selected && plots.length === 1} title={plot.name} className="h-auto min-h-8 max-w-full justify-start whitespace-normal px-2 text-xs aria-pressed:bg-muted/60 aria-[pressed=false]:text-muted-foreground aria-[pressed=false]:line-through"
              onClick={() => {
                if (!selected) setHidden(hidden.filter((id) => id !== plot.id));
                else if (plots.length > 1) setHidden([...hidden, plot.id]);
              }}>
              {swatch}{name}{value}
            </Button>
          );
        })}
      </div>
    )}
    <span className="sr-only">{plots.map(plot => {
      const { last, low } = stats.get(plot.id)!;
      const bottom = plot.underwater && low && low[1] < 0;
      const point = bottom ? low : last;
      return `${plot.name}，${bottom ? "谷底" : "末值"} ${point?.[0] ?? ""} ${formatHistoryValue(point?.[1], plot.unit)}`;
    }).join("。")}</span>
    <div id={compareId} hidden={!compare}>
      {compare && (pair ? <MetricComparison plots={plots} days={days} pair={pair} change={setSelection} />
        : <p className="text-xs text-muted-foreground">当前区间没有可对照的日期。</p>)}
    </div>
    <div id={summaryId} hidden={!summary}>
      {summary && <MetricWindowSummary plots={plots} dates={dates} />}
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
