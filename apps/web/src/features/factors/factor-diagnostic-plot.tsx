"use client";

import { BarChart, LineChart, ScatterChart } from "echarts/charts";
import { DataZoomComponent, GridComponent, LegendComponent, TooltipComponent } from "echarts/components";
import { init, use as register } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useRef, useState } from "react";

import { echartsThemeColor } from "@/lib/echarts-theme";

register([BarChart, LineChart, ScatterChart, DataZoomComponent, GridComponent, LegendComponent, TooltipComponent, SVGRenderer]);

type Series = { name: string; values: (number | null)[] };
export type DiagnosticPlot =
  | { kind: "time" | "bar" | "horizontal"; labels: string[]; series: Series[]; percent?: boolean; rank?: boolean }
  | { kind: "scatter"; points: { x: number; y: number; label: string }[]; percentile: boolean };

const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3 });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });

export function FactorDiagnosticPlot({ plot }: { plot: DiagnosticPlot }) {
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
      const token = (name: string, fallback: string) => echartsThemeColor(style, name, fallback);
      const muted = token("--muted-foreground", "#52647c");
      const border = token("--border", "#ccd6e3");
      const colors = [token("--primary", "#125fb0"), token("--chart-2", "#946400")];
      const axisLabel = { color: muted, hideOverlap: true };
      const valueAxis = {
        type: "value", splitLine: { lineStyle: { color: border } }, axisLabel,
      };
      const grid = { left: 54, right: 22, top: 22, bottom: 24 };
      const tooltip = { confine: true, renderMode: "richText" };
      if (plot.kind === "scatter") {
        chart.setOption({
          animation: false, color: colors, grid,
          tooltip: { ...tooltip, trigger: "item", formatter: "{b}" },
          xAxis: {
            ...valueAxis, min: plot.percentile ? 0 : undefined, max: plot.percentile ? 1 : undefined,
            axisLabel: { ...axisLabel, formatter: plot.percentile ? percent.format : number.format },
          },
          yAxis: { ...valueAxis, axisLabel: { ...axisLabel, formatter: percent.format } },
          series: [{
            type: "scatter", symbolSize: 6, itemStyle: { opacity: 0.58 },
            data: plot.points.map(({ x, y, label }) => ({ name: label, value: [x, y] })),
          }],
        });
      } else {
        const time = plot.kind === "time";
        const horizontal = plot.kind === "horizontal";
        const zoom = time && plot.labels.length > 66;
        const legend = plot.series.length > 1;
        const category = {
          type: "category", data: plot.labels, inverse: horizontal,
          axisLabel: { ...axisLabel, formatter: time ? (date: string) => date.slice(5) : undefined },
          axisTick: { show: false },
        };
        const value = {
          ...valueAxis, min: plot.rank ? -1 : undefined, max: plot.rank ? 1 : undefined,
          axisLabel: { ...axisLabel, formatter: plot.percent ? percent.format : number.format },
        };
        chart.setOption({
          animation: false, color: colors,
          grid: { ...grid, left: horizontal ? 75 : grid.left, top: legend ? 36 : grid.top, bottom: zoom ? 39 : grid.bottom },
          legend: legend ? { top: 0, textStyle: { color: muted } } : undefined,
          xAxis: horizontal ? value : category,
          yAxis: horizontal ? category : value,
          tooltip: { ...tooltip, trigger: "axis", valueFormatter: (value: number) => (plot.percent ? percent : number).format(value) },
          dataZoom: zoom ? [{ type: "slider", height: 14, bottom: 5, startValue: plot.labels.length - 66 }] : [],
          series: plot.series.map(({ name, values }) => ({
            name, type: time ? "line" : "bar", data: values,
            showSymbol: false, connectNulls: false, barMaxWidth: 19,
            itemStyle: horizontal && plot.rank ? {
              color: ({ value }: { value: number }) => value < 0 ? token("--chart-4", "#946400") : colors[0],
            } : undefined,
          })),
        });
      }
      observer = new ResizeObserver(() => chart?.resize());
      observer.observe(node);
    } catch {
      setFailed(true);
    }
    return () => {
      observer?.disconnect();
      chart?.dispose();
    };
  }, [plot]);
  return failed ? <p className="text-sm text-muted-foreground">可在图表明细中核对数值。</p>
    : <div className="h-56 min-w-0" ref={ref} aria-hidden="true" />;
}
