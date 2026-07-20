"use client";

import { useEffect, useMemo, useRef } from "react";
import type { EChartsOption } from "echarts";

import type {
  PythonBacktestRunRead,
  PythonStrategyValidationRead,
} from "@/types/backtest";

type ChartPalette = {
  background: string;
  border: string;
  danger: string;
  foreground: string;
  muted: string;
  primary: string;
  success: string;
  warning: string;
};

type ResearchChartProps = {
  ariaLabel: string;
  buildOption: (palette: ChartPalette) => EChartsOption;
  className?: string;
};

type ParameterCandidate = {
  rank: number;
  parameters: Record<string, unknown>;
  metric: number | null;
};

function ResearchChart({
  ariaLabel,
  buildOption,
  className = "h-[360px]",
}: ResearchChartProps) {
  const chartRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const element = chartRef.current;
    if (
      !element ||
      (typeof navigator !== "undefined" && navigator.userAgent.includes("jsdom"))
    ) {
      return;
    }
    let disposed = false;
    let chart: import("echarts").ECharts | null = null;
    let removeListeners = () => {};

    void import("echarts").then((echarts) => {
      if (disposed || !chartRef.current) {
        return;
      }
      const styles = getComputedStyle(document.documentElement);
      const color = (token: string, fallback: string) => {
        const value = styles.getPropertyValue(token).trim();
        if (!value) {
          return fallback;
        }
        const components = value.split(/\s+/);
        return components.length >= 3
          ? `hsl(${components[0]}, ${components[1]}, ${components[2]})`
          : fallback;
      };
      const palette: ChartPalette = {
        background: color("--background", "#ffffff"),
        border: color("--border", "#e2e8f0"),
        danger: color("--danger", "#dc2626"),
        foreground: color("--foreground", "#0f172a"),
        muted: color("--muted-foreground", "#64748b"),
        primary: color("--primary", "#2563eb"),
        success: color("--success", "#059669"),
        warning: color("--warning", "#d97706"),
      };
      chart = echarts.init(element, undefined, { renderer: "svg" });
      chart.setOption(buildOption(palette));
      const resize = () => chart?.resize();
      window.addEventListener("resize", resize);
      const observer =
        typeof ResizeObserver === "undefined" ? null : new ResizeObserver(resize);
      observer?.observe(element);
      element.dataset.chartReady = "true";
      removeListeners = () => {
        observer?.disconnect();
        window.removeEventListener("resize", resize);
      };
    });

    return () => {
      disposed = true;
      removeListeners();
      chart?.dispose();
    };
  }, [buildOption]);

  return (
    <div
      aria-label={ariaLabel}
      className={`${className} w-full min-w-0`}
      ref={chartRef}
      role="img"
    />
  );
}

export function ResearchEquityChart({
  result,
}: {
  result: PythonBacktestRunRead;
}) {
  const buildOption = useMemo(() => {
    const dates = result.equity.map((point) => point.trade_date);
    const initialCash = Number(result.initial_cash);
    const strategyReturns = result.equity.map((point) => {
      if (point.cumulative_return !== undefined) {
        return Number(point.cumulative_return);
      }
      return initialCash > 0 ? Number(point.total_equity) / initialCash - 1 : 0;
    });
    let peak = initialCash;
    const drawdowns = result.equity.map((point) => {
      if (point.drawdown !== undefined) {
        return Number(point.drawdown);
      }
      const equity = Number(point.total_equity);
      peak = Math.max(peak, equity);
      return peak > 0 ? equity / peak - 1 : 0;
    });
    const benchmarkReturns = result.equity.map((point) =>
      point.benchmark_cumulative_return === undefined ||
      point.benchmark_cumulative_return === null
        ? null
        : Number(point.benchmark_cumulative_return),
    );
    const exposures = result.equity.map((point) => {
      const equity = Number(point.total_equity);
      return equity > 0 ? Number(point.market_value) / equity : 0;
    });
    const returnsByDate = new Map(
      dates.map((tradeDate, index) => [tradeDate, strategyReturns[index]]),
    );
    const tradePoints = result.trades.map((trade) => ({
      name: `${trade.side === "buy" ? "买入" : "卖出"} ${trade.symbol}`,
      value: [trade.trade_date, returnsByDate.get(trade.trade_date) ?? null],
      itemStyle: {
        color: trade.side === "buy" ? "#059669" : "#dc2626",
      },
      symbol: trade.side === "buy" ? "triangle" : "diamond",
    }));
    const benchmarkLabel =
      typeof result.metrics.benchmark_symbol === "string"
        ? result.metrics.benchmark_symbol
        : "正式基准";

    return (palette: ChartPalette): EChartsOption => ({
      animationDuration: 280,
      textStyle: { color: palette.foreground, fontFamily: "inherit" },
      legend: {
        left: 8,
        top: 0,
        itemHeight: 8,
        itemWidth: 18,
        textStyle: { color: palette.muted, fontSize: 11 },
        data: [
          "策略累计收益",
          ...(benchmarkReturns.some((value) => value !== null)
            ? [benchmarkLabel]
            : []),
          "交易点位",
          "水下回撤",
          "市场暴露",
        ],
      },
      tooltip: {
        trigger: "axis",
        backgroundColor: palette.background,
        borderColor: palette.border,
        borderWidth: 1,
        textStyle: { color: palette.foreground, fontSize: 12 },
        valueFormatter: (value: unknown) =>
          typeof value === "number" ? `${(value * 100).toFixed(2)}%` : "—",
      },
      grid: [
        { left: 56, right: 22, top: 46, height: "43%" },
        { left: 56, right: 22, top: "61%", height: "13%" },
        { left: 56, right: 22, top: "81%", height: "10%" },
      ],
      xAxis: [0, 1, 2].map((gridIndex) => ({
        type: "category",
        gridIndex,
        boundaryGap: false,
        data: dates,
        axisLabel: {
          color: palette.muted,
          fontSize: 10,
          hideOverlap: true,
          show: gridIndex === 2,
        },
        axisLine: { lineStyle: { color: palette.border } },
        axisTick: { show: false },
      })),
      yAxis: [
        {
          type: "value",
          axisLabel: {
            color: palette.muted,
            fontSize: 10,
            formatter: (value: number) => `${(value * 100).toFixed(0)}%`,
          },
          splitLine: {
            lineStyle: { color: palette.border, opacity: 0.65, type: "dashed" },
          },
        },
        {
          type: "value",
          gridIndex: 1,
          max: 0,
          axisLabel: {
            color: palette.muted,
            fontSize: 10,
            formatter: (value: number) => `${(value * 100).toFixed(0)}%`,
          },
          splitLine: {
            lineStyle: { color: palette.border, opacity: 0.65, type: "dashed" },
          },
        },
        {
          type: "value",
          gridIndex: 2,
          min: 0,
          max: 1,
          axisLabel: {
            color: palette.muted,
            fontSize: 10,
            formatter: (value: number) => `${(value * 100).toFixed(0)}%`,
          },
          splitLine: { show: false },
        },
      ],
      series: [
        {
          name: "策略累计收益",
          type: "line",
          data: strategyReturns,
          showSymbol: dates.length < 16,
          symbolSize: 5,
          lineStyle: { color: palette.primary, width: 2.5 },
          itemStyle: { color: palette.primary },
        },
        ...(benchmarkReturns.some((value) => value !== null)
          ? [
              {
                name: benchmarkLabel,
                type: "line" as const,
                data: benchmarkReturns,
                connectNulls: false,
                showSymbol: false,
                lineStyle: {
                  color: palette.warning,
                  type: "dashed" as const,
                  width: 2,
                },
                itemStyle: { color: palette.warning },
              },
            ]
          : []),
        {
          name: "交易点位",
          type: "scatter",
          data: tradePoints,
          symbolSize: 9,
          z: 5,
        },
        {
          name: "水下回撤",
          type: "line",
          xAxisIndex: 1,
          yAxisIndex: 1,
          data: drawdowns,
          showSymbol: false,
          lineStyle: { color: palette.danger, width: 1.5 },
          areaStyle: { color: palette.danger, opacity: 0.12 },
          itemStyle: { color: palette.danger },
        },
        {
          name: "市场暴露",
          type: "line",
          xAxisIndex: 2,
          yAxisIndex: 2,
          data: exposures,
          showSymbol: false,
          step: "end",
          lineStyle: { color: palette.success, width: 1.5 },
          areaStyle: { color: palette.success, opacity: 0.1 },
          itemStyle: { color: palette.success },
        },
      ],
    });
  }, [result]);

  return (
    <ResearchChart
      ariaLabel="策略累计收益、正式基准、水下回撤、市场暴露与交易点位"
      buildOption={buildOption}
      className="h-[440px]"
    />
  );
}

export function ResearchMonthlyHeatmap({
  result,
}: {
  result: PythonBacktestRunRead;
}) {
  const buildOption = useMemo(() => {
    const monthly = new Map<string, number>();
    for (const point of result.equity) {
      const month = point.trade_date.slice(0, 7);
      const wealth = monthly.get(month) ?? 1;
      monthly.set(month, wealth * (1 + Number(point.daily_return)));
    }
    const years = Array.from(
      new Set(Array.from(monthly.keys()).map((key) => key.slice(0, 4))),
    ).sort();
    const values = Array.from(monthly.entries()).map(([month, wealth]) => [
      Number(month.slice(5, 7)) - 1,
      years.indexOf(month.slice(0, 4)),
      wealth - 1,
    ]);
    const maximum = Math.max(
      0.01,
      ...values.map((value) => Math.abs(Number(value[2]))),
    );
    return (palette: ChartPalette): EChartsOption => ({
      animationDuration: 240,
      tooltip: {
        position: "top",
        backgroundColor: palette.background,
        borderColor: palette.border,
        textStyle: { color: palette.foreground, fontSize: 12 },
        valueFormatter: (value: unknown) =>
          typeof value === "number" ? `${(value * 100).toFixed(2)}%` : "—",
      },
      grid: { left: 52, right: 28, top: 12, bottom: 48 },
      xAxis: {
        type: "category",
        data: Array.from({ length: 12 }, (_, index) => `${index + 1}月`),
        splitArea: { show: true },
        axisLabel: { color: palette.muted, fontSize: 10 },
        axisLine: { lineStyle: { color: palette.border } },
        axisTick: { show: false },
      },
      yAxis: {
        type: "category",
        data: years,
        splitArea: { show: true },
        axisLabel: { color: palette.muted, fontSize: 10 },
        axisLine: { lineStyle: { color: palette.border } },
        axisTick: { show: false },
      },
      visualMap: {
        min: -maximum,
        max: maximum,
        calculable: false,
        orient: "horizontal",
        left: "center",
        bottom: 2,
        textStyle: { color: palette.muted, fontSize: 10 },
        inRange: {
          color: [palette.danger, palette.background, palette.success],
        },
      },
      series: [
        {
          name: "月度收益",
          type: "heatmap",
          data: values,
          label: {
            show: true,
            color: palette.foreground,
            fontSize: 10,
            formatter: (item: { value?: unknown }) => {
              const value = Array.isArray(item.value)
                ? Number(item.value[2])
                : Number.NaN;
              return Number.isFinite(value) ? `${(value * 100).toFixed(1)}%` : "";
            },
          },
          itemStyle: {
            borderColor: palette.border,
            borderWidth: 1,
          },
        },
      ],
    });
  }, [result]);

  return (
    <ResearchChart
      ariaLabel="策略月度收益热力图"
      buildOption={buildOption}
      className="h-[240px]"
    />
  );
}

export function ResearchParameterChart({
  candidates,
  metricLabel,
}: {
  candidates: ParameterCandidate[];
  metricLabel: string;
}) {
  const buildOption = useMemo(
    () => (palette: ChartPalette): EChartsOption => ({
      animationDuration: 240,
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        backgroundColor: palette.background,
        borderColor: palette.border,
        textStyle: { color: palette.foreground, fontSize: 12 },
      },
      grid: { left: 58, right: 24, top: 24, bottom: 62 },
      xAxis: {
        type: "category",
        data: candidates.map((candidate) => `#${candidate.rank}`),
        axisLabel: { color: palette.muted, fontSize: 10 },
        axisLine: { lineStyle: { color: palette.border } },
        axisTick: { show: false },
      },
      yAxis: {
        type: "value",
        axisLabel: {
          color: palette.muted,
          fontSize: 10,
          formatter: (value: number) => `${(value * 100).toFixed(0)}%`,
        },
        splitLine: {
          lineStyle: { color: palette.border, opacity: 0.65, type: "dashed" },
        },
      },
      series: [
        {
          name: metricLabel,
          type: "bar",
          data: candidates.map((candidate) => ({
            value: candidate.metric,
            parameters: candidate.parameters,
          })),
          itemStyle: {
            color: palette.primary,
            borderRadius: [3, 3, 0, 0],
          },
          label: {
            show: candidates.length <= 12,
            position: "top",
            color: palette.muted,
            fontSize: 10,
            formatter: (item: { value?: unknown }) =>
              typeof item.value === "number"
                ? `${(item.value * 100).toFixed(1)}%`
                : "—",
          },
        },
      ],
    }),
    [candidates, metricLabel],
  );

  return (
    <ResearchChart
      ariaLabel={`参数候选${metricLabel}比较图`}
      buildOption={buildOption}
      className="h-[300px]"
    />
  );
}

export function ResearchValidationChart({
  result,
}: {
  result: PythonStrategyValidationRead;
}) {
  const buildOption = useMemo(() => {
    const foldCategories = result.folds.map((fold) => `Fold ${fold.fold}`);
    const stressCategories = result.cost_stress.map(
      (stress) => `${stress.label}成本`,
    );
    const categories = [...foldCategories, ...stressCategories];
    const foldReturns = result.folds.map((fold) =>
      numericMetric(fold.test_metrics.total_return),
    );
    const stressReturns = result.cost_stress.map((stress) =>
      numericMetric(stress.metrics.total_return),
    );
    return (palette: ChartPalette): EChartsOption => ({
      animationDuration: 240,
      legend: {
        top: 0,
        textStyle: { color: palette.muted, fontSize: 11 },
      },
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        backgroundColor: palette.background,
        borderColor: palette.border,
        textStyle: { color: palette.foreground, fontSize: 12 },
        valueFormatter: (value: unknown) =>
          typeof value === "number" ? `${(value * 100).toFixed(2)}%` : "—",
      },
      grid: { left: 58, right: 24, top: 42, bottom: 42 },
      xAxis: {
        type: "category",
        data: categories,
        axisLabel: { color: palette.muted, fontSize: 10 },
        axisLine: { lineStyle: { color: palette.border } },
        axisTick: { show: false },
      },
      yAxis: {
        type: "value",
        axisLabel: {
          color: palette.muted,
          fontSize: 10,
          formatter: (value: number) => `${(value * 100).toFixed(0)}%`,
        },
        splitLine: {
          lineStyle: { color: palette.border, opacity: 0.65, type: "dashed" },
        },
      },
      series: [
        {
          name: "样本外收益",
          type: "bar",
          data: [...foldReturns, ...stressCategories.map(() => null)],
          itemStyle: { color: palette.primary, borderRadius: [3, 3, 0, 0] },
        },
        {
          name: "成本压力收益",
          type: "bar",
          data: [...foldCategories.map(() => null), ...stressReturns],
          itemStyle: { color: palette.warning, borderRadius: [3, 3, 0, 0] },
        },
      ],
    });
  }, [result]);

  return (
    <ResearchChart
      ariaLabel="样本外 Fold 与成本压力收益比较图"
      buildOption={buildOption}
      className="h-[300px]"
    />
  );
}

function numericMetric(value: string | number | null | undefined) {
  if (value === null || value === undefined) {
    return null;
  }
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric : null;
}
