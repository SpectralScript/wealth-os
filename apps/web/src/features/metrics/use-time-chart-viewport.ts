"use client";

import type { init } from "echarts/core";
import { useCallback, useMemo, useRef, useState } from "react";

import type { ChartDateRange } from "./chart-date-range";
import { initialIndicatorRange, type IndicatorHistoryControls } from "./indicator-timeline";
import { chartCategoryPositions, chartCategoryTime, chartDayLabel, chartDayTime, clampChartWindow, type ChartWindow } from "./metric-chart-axis";

type ZoomEvent = { start?: number; end?: number; startValue?: number | string; endValue?: number | string };
const dayMillis = 86_400_000;

export function useTimeChartViewport(range: ChartDateRange, categories: readonly string[], history?: IndicatorHistoryControls, fullRange = false) {
  const calendarStart = chartDayTime(range.start);
  const latest = chartDayTime(range.end);
  const calendarEnd = Math.max(latest, calendarStart + dayMillis);
  const times = useMemo(() => categories.map(chartDayTime), [categories]);
  const grouped = times.length > 0;
  const min = grouped ? 0 : calendarStart;
  const max = grouped ? times.length - 1 : calendarEnd;
  const fixed = grouped ? times.length === 1 : calendarStart === latest;
  const step = grouped ? 1 : dayMillis;
  const recent = chartDayTime(initialIndicatorRange(range.end, range.start).start);
  const [selection, setSelection] = useState<ChartWindow>();
  const toAxis = useCallback((window: ChartWindow): ChartWindow => times.length
    ? chartCategoryPositions(times, window)
    : clampChartWindow(window, min, max),
  [times, min, max]);
  const visible = fixed ? { start: min, end: max } : toAxis(selection ?? { start: fullRange ? calendarStart : recent, end: calendarEnd });
  const latestState = useRef({ min, max, step, times, categories, history, visible, fixed });
  latestState.current = { min, max, step, times, categories, history, visible, fixed };

  const requestOlderAtEdge = useCallback((window = latestState.current.visible) => {
    const { min, step, history } = latestState.current;
    const padding = Math.max(7 * step, (window.end - window.start) / 5);
    if (history?.hasMore && !history.pending && window.start <= min + padding) history.loadOlder();
  }, []);

  const report = useCallback((window: ChartWindow) => {
    const { times, min, max } = latestState.current;
    const bounded = clampChartWindow(window, min, max);
    const next = times.length ? { start: chartCategoryTime(times, bounded.start), end: chartCategoryTime(times, bounded.end) } : bounded;
    latestState.current.visible = bounded;
    setSelection((previous) => previous?.start === next.start && previous.end === next.end ? previous : next);
    requestOlderAtEdge(bounded);
  }, [requestOlderAtEdge]);

  const handleZoom = useCallback((event: unknown) => {
    const payload = event as ZoomEvent & { batch?: ZoomEvent[] };
    const change = payload.batch?.[0] ?? payload;
    const { min, max, categories } = latestState.current;
    const span = max - min;
    const position = (value: number | string | undefined, percent: number | undefined) => {
      if (typeof value === "number") return value;
      const index = value === undefined ? -1 : categories.indexOf(value);
      return index >= 0 ? index : percent === undefined ? undefined : min + span * percent / 100;
    };
    const start = position(change.startValue, change.start);
    const end = position(change.endValue, change.end);
    if (!latestState.current.fixed && start !== undefined && end !== undefined &&
        Number.isFinite(start) && Number.isFinite(end)) report({ start, end });
  }, [report]);

  const dateAtAxis = useCallback((value: number | string) => {
    const { times, categories } = latestState.current;
    if (typeof value === "string") return categories.includes(value) ? value : undefined;
    return Number.isFinite(value) ? chartDayLabel(times.length ? chartCategoryTime(times, value) : value) : undefined;
  }, []);

  function selectRange(chart: ReturnType<typeof init> | undefined, start: string) {
    if (!chart || fixed) return;
    const window = toAxis({ start: chartDayTime(start), end: latest });
    chart.dispatchAction({ type: "dataZoom", dataZoomId: "timeline", startValue: window.start, endValue: window.end });
    report(window);
  }

  function navigate(chart: ReturnType<typeof init> | undefined, key: string) {
    if (!chart) return;
    if (fixed) {
      if (key === "ArrowLeft" || key === "Home") requestOlderAtEdge();
      return;
    }
    const width = visible.end - visible.start;
    const offset = Math.max(step, width / 4);
    const start = key === "Home" ? min
      : Math.max(min, Math.min(max - width, visible.start + (key === "ArrowLeft" ? -offset : offset)));
    const window = key === "End" ? toAxis({ start: recent, end: calendarEnd }) : { start, end: Math.min(max, start + width) };
    chart.dispatchAction({ type: "dataZoom", dataZoomId: "timeline", startValue: window.start, endValue: window.end });
    report(window);
  }

  const zoomOptions = useCallback((axes: number[]) => {
    const { visible, fixed } = latestState.current;
    const selection = { startValue: visible.start, endValue: visible.end, xAxisIndex: axes, filterMode: "filter" as const, throttle: 0 };
    return [
      { ...selection, id: "timeline", type: "inside", disabled: fixed, moveOnMouseMove: true, moveOnMouseWheel: false, zoomOnMouseWheel: true },
      { ...selection, id: "timeline-overview", type: "slider", show: !fixed, bottom: 8, height: 20, showDetail: false, brushSelect: false },
    ];
  }, []);

  const dates = {
    start: grouped ? categories[visible.start] : chartDayLabel(Math.min(visible.start, latest)),
    end: grouped ? categories[visible.end] : chartDayLabel(Math.min(visible.end, latest)),
  };
  return { min, max, dates, selectRange, dateAtAxis, handleZoom, navigate, zoomOptions, requestOlderAtEdge };
}
