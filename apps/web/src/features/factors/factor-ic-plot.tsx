"use client";

import { LineChart, ScatterChart } from "echarts/charts";
import { GridComponent, TitleComponent, TooltipComponent } from "echarts/components";
import { init, use as registerChartModules } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useRef, useState } from "react";

import { echartsThemeColor } from "@/lib/echarts-theme";
import type { FactorICPoint } from "@/types/program-run";
import type { OpenApiSchemas } from "@/types/openapi.generated";

registerChartModules([LineChart, ScatterChart, GridComponent, TitleComponent, TooltipComponent, SVGRenderer]);
const decayAxisValue = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });

export function FactorICPlot({ dates, points, trend = false }: {
  dates: string[];
  points: Pick<FactorICPoint, "cross_section" | "ic" | "rank_ic" | "observation_count">[];
  trend?: boolean;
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
      const color = (token: string, fallback: string) => echartsThemeColor(style, token, fallback);
      const foreground = color("--foreground", "#172033");
      const muted = color("--muted-foreground", "#52647c");
      const primary = color("--primary", "#125fb0");
      const border = color("--border", "#ccd6e3");
      const comparison = color("--chart-2", "#946400");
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
          name: label, type: trend ? "line" : "scatter", xAxisIndex: index, yAxisIndex: index, symbol, symbolSize: trend ? 6 : 10,
          itemStyle: { color },
          data: points.map((point) => ({
            name: `${point.cross_section} · ${label} ${point[key]} · ${point.observation_count} 个配对`,
            value: [point.cross_section, point[key]],
          })),
          tooltip: { formatter: "{b}" },
        })),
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
  }, [dates, points, trend]);
  return failed ? (
    <p className="text-sm text-muted-foreground">图表暂不可用，可在下方明细核对逐截面 IC。</p>
  ) : <div ref={ref} className="h-[19rem] w-full" aria-hidden="true" />;
}

export function FactorDecayPlot({ points, metric, valueKey = "rank_ic" }: {
  points: OpenApiSchemas["FactorResearchHorizonRead"][];
  metric: string;
  valueKey?: "rank_ic" | "long_short_return";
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
      const display = (value: number) => valueKey === "long_short_return"
        ? `${decayAxisValue.format(value * 100)}%` : decayAxisValue.format(value);
      chart.setOption({
        animation: false,
        grid: { left: 8, right: 16, top: 12, bottom: 6, containLabel: true },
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
          data: points.map((point) => ({
            name: `${point.horizon} 日 · ${metric} ${point[valueKey] == null ? "暂无" : display(point[valueKey])} · ${point.paired_count} 个配对`,
            value: [point.horizon, point[valueKey] ?? null],
          })),
        }],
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
  }, [points, metric, valueKey]);
  return failed ? <p className="text-sm text-muted-foreground">可在下方核对各周期结果。</p>
    : <div ref={ref} className="h-48 w-full" aria-hidden="true" />;
}
