"use client";

import { LineChart, ScatterChart } from "echarts/charts";
import { DataZoomComponent, GridComponent, LegendComponent, TooltipComponent } from "echarts/components";
import { init, use as registerCharts } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useRef } from "react";

import { MetricSeriesChart } from "@/features/metrics/metric-series-chart";
import { echartsThemeColor, financialTooltip } from "@/lib/echarts-theme";

registerCharts([LineChart, ScatterChart, DataZoomComponent, GridComponent, LegendComponent, TooltipComponent, SVGRenderer]);

export type ProtectionChartPoint = { label: string; price: number | null; line: number | null; trigger: boolean };

export function ProtectionChart({ points }: { points: ProtectionChartPoint[] }) {
  const start = points[0]?.label;
  const end = points.at(-1)?.label;
  if (!start || !end) return null;
  if (/^\d{4}-\d{2}-\d{2}$/.test(start) && /^\d{4}-\d{2}-\d{2}$/.test(end)) {
    return <MetricSeriesChart label="收盘价、上一期保护线和首次触发时点" range={{ start, end }} compact
      plots={[
        { id: "close", name: "收盘价", chart: "line", unit: "price", points: points.map((item) => [item.label, item.price]) },
        { id: "protection", name: "当期有效保护线", chart: "step", unit: "price", color: "--warning",
          points: points.map((item) => [item.label, item.line]) },
        { id: "trigger", name: "首次触发", chart: "points", unit: "price", color: "--destructive",
          points: points.flatMap((item) => item.trigger ? [[item.label, item.price]] : []) },
      ]} />;
  }
  return <ProtectionSessionChart points={points} />;
}

function ProtectionSessionChart({ points }: { points: ProtectionChartPoint[] }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const element = ref.current;
    if (!element || !points.length || navigator.userAgent.includes("jsdom")) return;
    const chart = init(element, undefined, { renderer: "svg" });
    const styles = getComputedStyle(document.documentElement);
    const color = (token: string, fallback: string) => echartsThemeColor(styles, token, fallback);
    const tick = color("--muted-foreground", "#64748b");
    const border = color("--border", "#cbd5e1");
    const labels = points.map((item) => item.label);
    chart.setOption({
      animation: false,
      textStyle: { fontFamily: "inherit", color: tick },
      legend: { top: 0, textStyle: { color: tick }, data: ["收盘价", "当期有效保护线", "首次触发"] },
      tooltip: { trigger: "axis", ...financialTooltip(styles) },
      dataZoom: [{ type: "inside", zoomOnMouseWheel: true, moveOnMouseMove: true, moveOnMouseWheel: false }],
      grid: { left: 54, right: 18, top: 38, bottom: 28 },
      xAxis: { type: "category", data: labels, axisLabel: { hideOverlap: true, color: tick } },
      yAxis: { type: "value", scale: true, axisLabel: { color: tick }, splitLine: { lineStyle: { color: border } } },
      series: [
        { name: "收盘价", type: "line", showSymbol: false, connectNulls: false, data: points.map((item) => item.price),
          itemStyle: { color: color("--primary", "#2563eb") } },
        { name: "当期有效保护线", type: "line", showSymbol: false, connectNulls: false, step: "end", data: points.map((item) => item.line),
          lineStyle: { type: "dashed" }, itemStyle: { color: color("--warning", "#b45309") } },
        { name: "首次触发", type: "scatter", data: points.map((item, index) => item.trigger ? [index, item.price] : null),
          symbolSize: 9, itemStyle: { color: color("--destructive", "#dc2626") } },
      ],
    });
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(element);
    return () => { observer.disconnect(); chart.dispose(); };
  }, [points]);
  return <div ref={ref} className="h-64 min-w-0" role="img" aria-label="收盘价、上一期保护线和首次触发时点" />;
}
