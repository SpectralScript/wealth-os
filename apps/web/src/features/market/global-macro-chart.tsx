"use client";

import { BarChart, LineChart, ScatterChart } from "echarts/charts";
import { DataZoomComponent, GridComponent, LegendScrollComponent, MarkLineComponent, TooltipComponent } from "echarts/components";
import { init, use as registerChartModules, type EChartsCoreOption } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useRef, useState } from "react";

import { EmptyState } from "@/components/ui/feedback-state";
import { echartsThemeColor, financialTooltip } from "@/lib/echarts-theme";

registerChartModules([BarChart, DataZoomComponent, LineChart, ScatterChart, GridComponent, LegendScrollComponent, MarkLineComponent, TooltipComponent, SVGRenderer]);

type ChartLine =
  | { name: string; points: (number | null)[] }
  | { name: string; points: [string, number | null][] };

export function GlobalMacroChart({ label, unit, lines, categories, steps = false, formatValue, inverse = false, showPoints = false, zoom = false, bars = false, integer = false, area = false, pointsOnly = false, reference, signedBars = false, height = "normal" }: {
  label: string;
  unit: string;
  lines: ChartLine[];
  categories?: string[];
  steps?: boolean;
  formatValue?: (value: number) => string;
  inverse?: boolean;
  showPoints?: boolean;
  zoom?: boolean;
  bars?: boolean;
  integer?: boolean;
  area?: boolean;
  pointsOnly?: boolean;
  reference?: { value: number; label: string };
  signedBars?: boolean;
  height?: "normal" | "compact";
}) {
  const element = useRef<HTMLDivElement>(null);
  const layout = useRef<ReturnType<typeof init> | undefined>(undefined);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const node = element.current;
    if (!node) return;
    let observer: ResizeObserver | undefined;
    try {
      const chart = init(node, undefined, { renderer: "svg" });
      layout.current = chart;
      observer = new ResizeObserver(() => chart.resize());
      observer.observe(node);
    } catch {
      setFailed(true);
    }
    return () => {
      observer?.disconnect();
      layout.current?.dispose();
      layout.current = undefined;
    };
  }, []);

  useEffect(() => {
    const chart = layout.current;
    const node = element.current;
    if (!chart || !node) return;
    const style = getComputedStyle(node);
    const color = (token: string) => echartsThemeColor(style, token);
    const markLine = reference ? {
      silent: true, symbol: "none", label: { position: "insideEndTop", color: color("--muted-foreground") },
      lineStyle: { color: color("--muted-foreground"), type: "dashed" },
      data: [{ yAxis: reference.value, name: reference.label, label: { formatter: "{b}" } }],
    } : undefined;
    const option: EChartsCoreOption = {
      animation: false,
      color: [color("--primary"), color("--chart-2"), color("--chart-3"), color("--chart-4")],
      textStyle: { color: color("--muted-foreground"), fontFamily: style.fontFamily },
      grid: { left: 68, right: 18, top: lines.length > 1 ? 50 : 32, bottom: zoom ? 69 : 34 },
      dataZoom: zoom ? [{ type: "slider", bottom: 9, height: 22, showDetail: false, filterMode: "none" }] : undefined,
      legend: lines.length > 1 ? {
        type: "scroll", top: 0, left: 8, right: 8,
        textStyle: { color: color("--muted-foreground") },
        pageTextStyle: { color: color("--muted-foreground") },
        pageIconColor: color("--muted-foreground"),
        pageIconInactiveColor: color("--border"),
      } : undefined,
      tooltip: {
        trigger: pointsOnly ? "item" : "axis", ...financialTooltip(style),
        valueFormatter: (value: unknown) => {
          const number: unknown = Array.isArray(value) ? value[1] : value;
          return typeof number === "number"
            ? formatValue?.(number) ?? `${number.toLocaleString("zh-CN", { maximumFractionDigits: 4 })} ${unit}` : "—";
        },
      },
      xAxis: categories ? {
        type: "category", axisTick: { show: false }, axisLabel: { hideOverlap: true }, data: categories,
      } : { type: "time", axisLabel: { hideOverlap: true }, axisTick: { show: false } },
      yAxis: {
        type: "value", scale: !bars, name: unit, splitNumber: 4, inverse, minInterval: integer ? 1 : undefined,
        ...(reference ? {
          min: (extent: { min: number }) => Math.min(extent.min, reference.value),
          max: (extent: { max: number }) => Math.max(extent.max, reference.value),
        } : {}),
        axisLabel: formatValue ? { formatter: formatValue } : undefined,
        splitLine: { lineStyle: { color: color("--border") } },
      },
      series: lines.map(({ name, points }, index) => bars ? {
        name, type: "bar", barMaxWidth: 22, markLine: index === 0 ? markLine : undefined,
        data: signedBars ? points.map((value) => {
          const observed = Array.isArray(value) ? value[1] : value;
          return { value, itemStyle: { color: color(typeof observed === "number" && observed < 0 ? "--market-fall" : "--market-rise") } };
        }) : points,
      } : pointsOnly
        ? {
          name, type: "scatter", data: points,
          symbol: ["circle", "emptyDiamond", "emptyTriangle", "emptyRect"][index % 4],
          symbolSize: 7 + (index % 4) * 4,
          z: 7 - (index % 4),
          markLine: index === 0 ? markLine : undefined,
        } : ({
        name, type: "line", markLine: index === 0 ? markLine : undefined, areaStyle: area ? { opacity: 0.15 } : undefined,
        showSymbol: showPoints || Boolean(categories) || points.length < 10, symbolSize: 6,
        step: steps ? "end" : false, connectNulls: false, data: points,
        lineStyle: { width: 2, type: index ? "dashed" : "solid" },
      })),
    };
    chart.setOption(option, { notMerge: true });
  }, [categories, lines, steps, unit, formatValue, inverse, showPoints, zoom, bars, integer, area, pointsOnly, reference, signedBars]);

  return failed ? <EmptyState title="图表暂不可用" /> :
    <div ref={element} role="region" aria-label={label} className={height === "compact" ? "h-52 w-full min-w-0 overflow-hidden sm:h-56" : "h-64 w-full min-w-0 overflow-hidden sm:h-72"} />;
}
