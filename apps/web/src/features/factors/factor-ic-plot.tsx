"use client";

import { LineChart, ScatterChart } from "echarts/charts";
import { AxisPointerComponent, DataZoomComponent, GridComponent, MarkLineComponent, TitleComponent, TooltipComponent } from "echarts/components";
import { init, use as registerChartModules } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { formatISO, parseISO, subMonths } from "date-fns";
import { useEffect, useRef, useState } from "react";

import { echartsThemeColor } from "@/lib/echarts-theme";
import type { FactorICPoint } from "@/types/program-run";
import type { OpenApiSchemas } from "@/types/openapi.generated";

registerChartModules([LineChart, ScatterChart, AxisPointerComponent, DataZoomComponent, GridComponent, MarkLineComponent,
  TitleComponent, TooltipComponent, SVGRenderer]);
const decayAxisValue = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });

export function FactorICPlot({ dates, points, trend = false, activeDate, extent = 1, onInspect }: {
  dates: string[];
  points: Pick<FactorICPoint, "cross_section" | "ic" | "rank_ic" | "observation_count">[];
  trend?: boolean;
  activeDate?: string;
  extent?: number;
  onInspect?: (day: string) => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const chartRef = useRef<ReturnType<typeof init> | undefined>(undefined);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    let chart: ReturnType<typeof init> | undefined;
    let observer: ResizeObserver | undefined;
    try {
      chart = init(node, undefined, { renderer: "svg" });
      chartRef.current = chart;
      const style = getComputedStyle(node);
      const color = (token: string, fallback: string) => echartsThemeColor(style, token, fallback);
      const foreground = color("--foreground", "#172033");
      const muted = color("--muted-foreground", "#52647c");
      const primary = color("--primary", "#125fb0");
      const border = color("--border", "#ccd6e3");
      const comparison = color("--chart-2", "#946400");
      const byDay = new Map(points.map((point) => [point.cross_section, point]));
      const last = dates.at(-1);
      const recentStart = last && formatISO(subMonths(parseISO(last), 3), { representation: "date" });
      const zoom = trend && dates.length > 1;
      const metrics = [
        { key: "ic", label: "IC", top: 4, color: primary, symbol: "circle" },
        { key: "rank_ic", label: "Rank IC", top: 155, color: comparison, symbol: "diamond" },
      ] as const;
      chart.setOption({
        animation: false,
        textStyle: { color: foreground, fontFamily: "inherit" },
        title: metrics.map(({ label, top }) => ({
          text: label, left: 5, top, textStyle: { color: foreground, fontSize: 12 },
        })),
        grid: metrics.map(({ top }) => ({ left: 39, right: 21, top: top + 24, height: 105 })),
        axisPointer: { link: [{ xAxisIndex: [0, 1] }] },
        dataZoom: zoom ? [{
          type: "slider", xAxisIndex: [0, 1], height: 14, bottom: 6,
          startValue: dates.find((date) => recentStart && date >= recentStart) ?? dates[0], endValue: last,
          borderColor: border, textStyle: { color: muted },
        }, { type: "inside", xAxisIndex: [0, 1], zoomOnMouseWheel: "ctrl" }] : [],
        tooltip: { trigger: "item", renderMode: "richText", confine: true },
        xAxis: metrics.map((_, index) => ({
          gridIndex: index, type: "category", data: dates,
          axisLabel: { color: muted, hideOverlap: true, formatter: (date: string) => date.slice(5) },
          axisTick: { show: false },
        })),
        yAxis: metrics.map((_, index) => ({
          gridIndex: index, type: "value", min: -1, max: 1, interval: 1,
          axisLabel: { color: muted }, splitLine: { lineStyle: { color: border } },
        })),
        series: metrics.map(({ key, label, color, symbol }, index) => ({
          id: key,
          name: label, type: trend ? "line" : "scatter", xAxisIndex: index, yAxisIndex: index, symbol, symbolSize: trend ? 6 : 10,
          showSymbol: !trend || points.length < 35,
          itemStyle: { color }, lineStyle: { color }, connectNulls: false,
          data: dates.map((day) => {
            const point = byDay.get(day);
            return {
              name: point ? `${day} · ${label} ${point[key]} · ${point.observation_count} 个配对` : day,
              value: [day, point?.[key] ?? null],
            };
          }),
          tooltip: { formatter: "{b}" },
        })),
      });
      const opened = chart;
      if (onInspect) opened.getZr().on("click", ({ offsetX, offsetY }) => {
        const axis = [0, 1].find((gridIndex) => opened.containPixel({ gridIndex }, [offsetX, offsetY]));
        if (axis == null) return;
        const position = opened.convertFromPixel({ xAxisIndex: axis }, offsetX);
        const day = typeof position === "number" ? dates[Math.round(position)] : undefined;
        if (day) onInspect(day);
      });
      observer = new ResizeObserver(() => chart?.resize());
      observer.observe(node);
    } catch {
      setFailed(true);
    }
    return () => {
      observer?.disconnect();
      chart?.dispose();
      chartRef.current = undefined;
    };
  }, [dates, points, trend, onInspect]);

  useEffect(() => {
    chartRef.current?.setOption({ yAxis: [0, 1].map((gridIndex) => ({
      gridIndex, min: -extent, max: extent, interval: extent / 2,
      axisLabel: { formatter: (value: number) => decayAxisValue.format(value) },
    })) });
  }, [extent, dates, points, trend, onInspect]);

  useEffect(() => {
    const chart = chartRef.current;
    const node = ref.current;
    if (!chart || !node) return;
    const style = getComputedStyle(node);
    const muted = echartsThemeColor(style, "--muted-foreground", "#52647c");
    const selected = echartsThemeColor(style, "--primary", "#125fb0");
    const markLine = {
      silent: true, symbol: "none", label: { show: false },
      lineStyle: { color: muted, type: "dashed" },
      data: [{ yAxis: 0 }, ...(activeDate ? [{ xAxis: activeDate, lineStyle: { color: selected, type: "solid" } }] : [])],
    };
    chart.setOption({ series: [{ id: "ic", markLine }, { id: "rank_ic", markLine }] });
    const index = activeDate ? dates.indexOf(activeDate) : -1;
    if (!trend || index < 0 || dates.length < 2) return;
    const view = (chart.getOption().dataZoom as { start?: number; end?: number }[] | undefined)?.[0];
    const start = view?.start ?? 0;
    const end = view?.end ?? 100;
    const position = index / (dates.length - 1) * 100;
    if (position < start || position > end) {
      const span = end - start;
      const next = Math.max(0, Math.min(position - span / 2, 100 - span));
      chart.dispatchAction({ type: "dataZoom", dataZoomIndex: 0, start: next, end: next + span });
    }
  }, [activeDate, dates, points, trend, onInspect]);
  return failed ? (
    <p className="text-sm text-muted-foreground">图表暂不可用，可在下方明细核对逐截面 IC。</p>
  ) : <div ref={ref} className={trend && dates.length > 1 ? "h-[21rem] w-full" : "h-[19rem] w-full"} aria-hidden="true" />;
}

export function FactorDecayPlot({ points, metric, valueKey = "rank_ic", activeHorizon, onSelect }: {
  points: OpenApiSchemas["FactorResearchHorizonRead"][];
  metric: string;
  valueKey?: "rank_ic" | "long_short_return";
  activeHorizon?: number;
  onSelect?: (horizon: number) => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    let chart: ReturnType<typeof init> | undefined;
    let observer: ResizeObserver | undefined;
    try {
      chart = init(node, undefined, { renderer: "svg" });
      const style = getComputedStyle(node);
      const axis = echartsThemeColor(style, "--muted-foreground", "#52647c");
      const grid = echartsThemeColor(style, "--border", "#ccd6e3");
      const primary = echartsThemeColor(style, "--primary", "#125fb0");
      const emphasis = echartsThemeColor(style, "--chart-4", "#946400");
      const display = (value: number) => valueKey === "long_short_return"
        ? `${decayAxisValue.format(value * 100)}%` : decayAxisValue.format(value);
      chart.setOption({
        animation: false,
        grid: { left: 52, right: 24, top: 12, bottom: 32 },
        xAxis: {
          type: "value", min: 0, minInterval: 1, boundaryGap: [0, "7%"],
          axisLine: { lineStyle: { color: axis } },
          axisLabel: { color: axis, hideOverlap: true, formatter: "{value} 日" },
          splitLine: { show: false },
        },
        yAxis: {
          type: "value",
          axisLabel: { color: axis, formatter: display },
          splitLine: { lineStyle: { color: grid } },
        },
        tooltip: { trigger: "item", renderMode: "richText", confine: true, formatter: "{b}" },
        series: [{
          type: "line", symbolSize: 8, connectNulls: false,
          itemStyle: { color: primary }, lineStyle: { color: primary },
          markLine: { silent: true, symbol: "none", label: { show: false },
            lineStyle: { color: axis, type: "dashed" }, data: [{ yAxis: 0 }] },
          data: points.map((point) => ({
            name: `${point.horizon} 日 · ${metric} ${point[valueKey] == null ? "暂无" : display(point[valueKey])} · ${point.paired_count} 个配对`,
            value: [point.horizon, point[valueKey] ?? null],
            symbolSize: point.horizon === activeHorizon ? 12 : 8,
            itemStyle: point.horizon === activeHorizon ? { color: emphasis } : undefined,
          })),
        }],
      });
      if (onSelect) chart.on("click", "series", ({ dataIndex }) => {
        const selected = points[dataIndex];
        if (selected) onSelect(selected.horizon);
      });
      observer = new ResizeObserver(() => chart?.resize());
      observer.observe(node);
    } catch {
      setFailed(true);
    }
    return () => {
      observer?.disconnect();
      chart?.dispose();
    };
  }, [points, metric, valueKey, activeHorizon, onSelect]);
  return failed ? <p className="text-sm text-muted-foreground">可在下方核对各周期结果。</p>
    : <div ref={ref} className="h-48 w-full" aria-hidden="true" />;
}
