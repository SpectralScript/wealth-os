"use client";

import { LineChart } from "echarts/charts";
import { GridComponent, LegendComponent, TooltipComponent } from "echarts/components";
import { init, use as registerChartModules, type EChartsCoreOption } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useRef, useState } from "react";

import { EmptyState } from "@/components/ui/feedback-state";
import { echartsThemeColor } from "@/lib/echarts-theme";

registerChartModules([LineChart, GridComponent, LegendComponent, TooltipComponent, SVGRenderer]);

type ChartLine =
  | { name: string; points: (number | null)[] }
  | { name: string; points: [string, number][] };

export function GlobalMacroChart({ label, unit, lines, categories, steps = false }: {
  label: string;
  unit: string;
  lines: ChartLine[];
  categories?: string[];
  steps?: boolean;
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
    const option: EChartsCoreOption = {
      animation: false,
      color: [color("--primary"), color("--chart-2"), color("--chart-3")],
      textStyle: { color: color("--muted-foreground"), fontFamily: style.fontFamily },
      grid: { left: 68, right: 18, top: lines.length > 1 ? 50 : 32, bottom: 34 },
      legend: lines.length > 1 ? { top: 0, textStyle: { color: color("--muted-foreground") } } : undefined,
      tooltip: {
        trigger: "axis", renderMode: "richText", confine: true,
        valueFormatter: (value: unknown) => {
          const number: unknown = Array.isArray(value) ? value[1] : value;
          return typeof number === "number"
            ? `${number.toLocaleString("zh-CN", { maximumFractionDigits: 4 })} ${unit}` : "—";
        },
      },
      xAxis: categories ? {
        type: "category", axisTick: { show: false }, axisLabel: { hideOverlap: true }, data: categories,
      } : { type: "time", axisLabel: { hideOverlap: true }, axisTick: { show: false } },
      yAxis: {
        type: "value", scale: true, name: unit, splitNumber: 4,
        splitLine: { lineStyle: { color: color("--border") } },
      },
      series: lines.map(({ name, points }, index) => ({
        name, type: "line",
        showSymbol: Boolean(categories) || points.length < 10, symbolSize: 6,
        step: steps ? "end" : false, connectNulls: false, data: points,
        lineStyle: { width: 2, type: index ? "dashed" : "solid" },
      })),
    };
    chart.setOption(option, { notMerge: true });
  }, [categories, lines, steps, unit]);

  return failed ? <EmptyState title="图表暂不可用" /> :
    <div ref={element} role="region" aria-label={label} className="h-64 w-full min-w-0 sm:h-72" />;
}
