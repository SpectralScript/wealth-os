"use client";

import { BarChart, LineChart, type BarSeriesOption, type LineSeriesOption } from "echarts/charts";
import { GridComponent, LegendScrollComponent, TooltipComponent } from "echarts/components";
import { init, use as registerChartModules } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useRef, useState } from "react";

import { EmptyState } from "@/components/ui/feedback-state";
import { echartsThemeColor, financialTooltip } from "@/lib/echarts-theme";

registerChartModules([BarChart, LineChart, GridComponent, LegendScrollComponent, TooltipComponent, SVGRenderer]);

export type BreadthChartLine = {
  name: string;
  color: "--primary" | "--chart-2" | "--chart-3" | "--chart-4" | "--chart-5" | "--market-rise" | "--market-fall" | "--muted-foreground";
  values: (number | null)[];
  type?: "bar";
  unit: "%" | "百分点";
};

export function MarketBreadthChart({ dates, benchmark, lines, fixedRatio, separateChange, onDate, compact = false,
  axisName = "占比", ariaLabel, valueRange, fallbackDescription = "可在日期明细中查看数值。",
}: {
  dates: readonly string[]; benchmark: { name: string; values: (number | null)[] };
  lines: readonly BreadthChartLine[]; fixedRatio: boolean; separateChange: boolean; onDate: (date: string) => void;
  compact?: boolean;
  axisName?: string;
  ariaLabel?: string;
  valueRange?: readonly [number, number];
  fallbackDescription?: string | null;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    let chart: ReturnType<typeof init> | undefined;
    let resize: ResizeObserver | undefined;
    try {
      chart = init(node, undefined, { renderer: "svg" });
      const css = getComputedStyle(node);
      const color = (token: string) => echartsThemeColor(css, token);
      const hasBenchmark = benchmark.values.some((value) => value != null);
      const panel = hasBenchmark ? 1 : 0;
      const grids = hasBenchmark
        ? [{ left: 58, right: 48, top: 27, height: 88 }, { left: 58, right: 48, top: 179, bottom: 33 }]
        : [{ left: compact ? 45 : 58, right: compact ? 19 : 48, top: compact ? 14 : 65, bottom: 28 }];
      const axis = (gridIndex: number) => ({
        type: "category" as const, gridIndex, data: [...dates], boundaryGap: true,
        axisLabel: {
          show: gridIndex === panel, hideOverlap: true, formatter: (value: string) => /^\d{4}-/.test(value) ? value.slice(5) : value,
        },
        axisTick: { show: false },
        axisLine: { lineStyle: { color: color("--border") } },
      });
      const gridLine = { lineStyle: { color: color("--border") } };
      const ratioAxis = {
        type: "value" as const, gridIndex: panel, name: compact ? "" : axisName,
        ...(fixedRatio ? { min: 0, max: 100, interval: 25 } : valueRange ? { min: valueRange[0], max: valueRange[1] } : {}),
        splitNumber: 4, splitLine: gridLine, axisLabel: { formatter: "{value}%" },
      };
      const yAxes = [
        ...(hasBenchmark ? [{
          type: "value" as const, gridIndex: 0, scale: true, splitNumber: 2, name: benchmark.name,
          splitLine: gridLine, axisLabel: { formatter: (value: number) => String(Math.round(value)) },
        }] : []),
        ratioAxis,
        ...(separateChange ? [{
          type: "value" as const, gridIndex: panel, position: "right" as const, name: "百分点",
          splitNumber: 4, splitLine: { show: false },
        }] : []),
      ];
      const breadthSeries: (LineSeriesOption | BarSeriesOption)[] = lines.map((line) => {
        const shared = {
          name: line.name, xAxisIndex: panel, yAxisIndex: separateChange && line.unit === "百分点" ? panel + 1 : panel,
          itemStyle: { color: color(line.color) }, data: line.values,
          tooltip: { valueFormatter: (value: unknown) => typeof value === "number" ? `${value.toFixed(2)}${line.unit}` : "—" },
        };
        return line.type === "bar" ? { ...shared, type: "bar", barMaxWidth: 10, itemStyle: { color: color(line.color), opacity: 0.55 } } :
          { ...shared, type: "line", showSymbol: false, connectNulls: false, lineStyle: { width: 2 } };
      });
      chart.setOption({
        animation: false,
        textStyle: { color: color("--muted-foreground"), fontFamily: css.fontFamily },
        grid: grids,
        xAxis: grids.map((_, index) => axis(index)),
        yAxis: yAxes,
        legend: {
          type: "scroll", show: !compact, top: hasBenchmark ? 127 : 8, left: 12, right: 12,
          textStyle: { color: color("--muted-foreground") }, data: lines.map((line) => line.name),
        },
        axisPointer: { link: [{ xAxisIndex: "all" }] },
        tooltip: { trigger: "axis", ...financialTooltip(css) },
        series: [
          ...(hasBenchmark ? [{
            type: "line", name: benchmark.name, data: benchmark.values, showSymbol: false, connectNulls: false,
            itemStyle: { color: color("--primary") },
            tooltip: { valueFormatter: (value: unknown) => typeof value === "number" ? value.toFixed(2) : "—" },
          }] : []),
          ...breadthSeries,
        ],
      });
      chart.on("updateAxisPointer", (event) => {
        if (!event || typeof event !== "object" || !("axesInfo" in event) || !Array.isArray(event.axesInfo)) return;
        const position: unknown = event.axesInfo[0]?.value;
        const day = typeof position === "number" ? dates[position] : position;
        if (typeof day === "string" && dates.includes(day)) onDate(day);
      });
      resize = new ResizeObserver(() => chart?.resize());
      resize.observe(node);
    } catch {
      setFailed(true);
    }
    return () => {
      resize?.disconnect();
      chart?.dispose();
    };
  }, [dates, benchmark, lines, fixedRatio, separateChange, onDate, compact, axisName, valueRange]);

  if (failed) return <EmptyState title="图表暂不可用">{fallbackDescription}</EmptyState>;
  return <div ref={ref} role="region" aria-label={ariaLabel ?? (compact ? "近 10 日市场广度 B20" : "市场广度与基准联动图")}
    className={compact ? "h-48 w-full min-w-0 sm:h-56" : "h-[22rem] w-full min-w-0 sm:h-[25rem]"} />;
}
