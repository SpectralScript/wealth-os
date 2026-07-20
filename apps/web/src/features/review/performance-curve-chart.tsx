"use client";

import { useEffect, useRef } from "react";

import type { PerformanceAnalyticsPoint } from "@/types/review";

type PerformanceCurveChartProps = {
  points: PerformanceAnalyticsPoint[];
  benchmarkLabel: string | null;
};

export function PerformanceCurveChart({
  points,
  benchmarkLabel,
}: PerformanceCurveChartProps) {
  const chartRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const element = chartRef.current;
    if (
      !element ||
      points.length === 0 ||
      (typeof navigator !== "undefined" && navigator.userAgent.includes("jsdom"))
    ) {
      return;
    }
    let disposed = false;
    let chart: import("echarts").ECharts | null = null;
    let cleanupChartListeners = () => {};

    void import("echarts").then((echarts) => {
      if (disposed || !chartRef.current) {
        return;
      }
      const styles = getComputedStyle(document.documentElement);
      const color = (token: string, fallback: string) => {
        const value = styles.getPropertyValue(token).trim();
        return value ? `hsl(${value})` : fallback;
      };
      const foreground = color("--foreground", "#0f172a");
      const muted = color("--muted-foreground", "#64748b");
      const border = color("--border", "#e2e8f0");
      const primary = color("--primary", "#2563eb");
      const danger = color("--danger", "#dc2626");
      const warning = color("--warning", "#d97706");
      const background = color("--background", "#ffffff");

      chart = echarts.init(element, undefined, { renderer: "svg" });
      chart.setOption({
        animationDuration: 320,
        textStyle: {
          color: foreground,
          fontFamily: "inherit",
        },
        legend: {
          left: 8,
          top: 0,
          itemHeight: 8,
          itemWidth: 18,
          textStyle: { color: muted, fontSize: 11 },
          data: benchmarkLabel ? ["组合 TWR", benchmarkLabel, "水下回撤"] : ["组合 TWR", "水下回撤"],
        },
        tooltip: {
          trigger: "axis",
          backgroundColor: background,
          borderColor: border,
          borderWidth: 1,
          textStyle: { color: foreground, fontSize: 12 },
          valueFormatter: (value: unknown) =>
            typeof value === "number" ? `${(value * 100).toFixed(2)}%` : "—",
        },
        grid: [
          { left: 52, right: 20, top: 42, height: "50%" },
          { left: 52, right: 20, top: "73%", height: "18%" },
        ],
        xAxis: [
          {
            type: "category",
            boundaryGap: false,
            data: points.map((point) => point.performance_date),
            axisLabel: { color: muted, fontSize: 10, hideOverlap: true },
            axisLine: { lineStyle: { color: border } },
            axisTick: { show: false },
          },
          {
            type: "category",
            gridIndex: 1,
            boundaryGap: false,
            data: points.map((point) => point.performance_date),
            axisLabel: { show: false },
            axisLine: { lineStyle: { color: border } },
            axisTick: { show: false },
          },
        ],
        yAxis: [
          {
            type: "value",
            axisLabel: {
              color: muted,
              fontSize: 10,
              formatter: (value: number) => `${(value * 100).toFixed(0)}%`,
            },
            splitLine: { lineStyle: { color: border, type: "dashed", opacity: 0.65 } },
          },
          {
            type: "value",
            gridIndex: 1,
            max: 0,
            axisLabel: {
              color: muted,
              fontSize: 10,
              formatter: (value: number) => `${(value * 100).toFixed(0)}%`,
            },
            splitLine: { lineStyle: { color: border, type: "dashed", opacity: 0.65 } },
          },
        ],
        series: [
          {
            name: "组合 TWR",
            type: "line",
            data: points.map((point) => Number(point.cumulative_return)),
            showSymbol: points.length < 16,
            symbolSize: 5,
            smooth: false,
            lineStyle: { color: primary, width: 2.5 },
            itemStyle: { color: primary },
            emphasis: { focus: "series" },
          },
          ...(benchmarkLabel
            ? [
                {
                  name: benchmarkLabel,
                  type: "line",
                  data: points.map((point) =>
                    point.benchmark_cumulative_return === null
                      ? null
                      : Number(point.benchmark_cumulative_return),
                  ),
                  connectNulls: false,
                  showSymbol: false,
                  lineStyle: { color: warning, width: 2, type: "dashed" },
                  itemStyle: { color: warning },
                  emphasis: { focus: "series" },
                },
              ]
            : []),
          {
            name: "水下回撤",
            type: "line",
            xAxisIndex: 1,
            yAxisIndex: 1,
            data: points.map((point) => Number(point.drawdown)),
            showSymbol: false,
            lineStyle: { color: danger, width: 1.5 },
            areaStyle: { color: danger, opacity: 0.12 },
            itemStyle: { color: danger },
            emphasis: { focus: "series" },
          },
        ],
      });

      const resize = () => chart?.resize();
      window.addEventListener("resize", resize);
      const observer =
        typeof ResizeObserver === "undefined" ? null : new ResizeObserver(resize);
      observer?.observe(element);
      element.dataset.chartReady = "true";
      cleanupChartListeners = () => {
        observer?.disconnect();
        window.removeEventListener("resize", resize);
      };
    });

    return () => {
      disposed = true;
      cleanupChartListeners();
      chart?.dispose();
    };
  }, [benchmarkLabel, points]);

  return (
    <div
      aria-label={
        benchmarkLabel
          ? `组合 TWR、${benchmarkLabel}与水下回撤时间序列`
          : "组合 TWR 与水下回撤时间序列"
      }
      className="h-[360px] w-full min-w-0"
      ref={chartRef}
      role="img"
    />
  );
}
