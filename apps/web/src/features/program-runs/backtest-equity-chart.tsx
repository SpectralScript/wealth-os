"use client";

import { LineChart } from "echarts/charts";
import { GridComponent, MarkAreaComponent, TooltipComponent } from "echarts/components";
import { init, use as registerChartModules } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useRef, useState } from "react";

import type { BacktestDrawdownEpisode, BacktestOverviewPoint } from "@/types/program-run";

registerChartModules([LineChart, GridComponent, MarkAreaComponent, TooltipComponent, SVGRenderer]);

const money = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const axisMoney = new Intl.NumberFormat("zh-CN", { notation: "compact", maximumFractionDigits: 4 });

export function BacktestEquityChart({ points, episode }: {
  points: BacktestOverviewPoint[];
  episode: BacktestDrawdownEpisode | null;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const node = ref.current;
    if (!node || points.length === 0) return;
    let chart: ReturnType<typeof init> | undefined;
    let observer: ResizeObserver | undefined;
    try {
      chart = init(node, undefined, { renderer: "svg" });
      const style = getComputedStyle(node);
      const foreground = getComputedStyle(node.parentElement ?? node).color;
      const primary = style.color;
      const border = style.borderTopColor;
      const dates = points.map((point) => point.trade_date);
      const episodeDates = episode
        ? dates.filter((date) => (episode.peak_date === null || episode.peak_date <= date) && date <= episode.trough_date)
        : [];
      chart.setOption({
        animation: false,
        textStyle: { color: foreground },
        tooltip: {
          trigger: "axis", confine: true,
          valueFormatter: (value: unknown) => `${money.format(Number(value))} 元`,
        },
        grid: { top: 24, left: 58, right: 38, bottom: 32 },
        xAxis: { type: "category", data: dates, boundaryGap: dates.length === 1, axisLabel: { hideOverlap: true, color: foreground } },
        yAxis: {
          type: "value", scale: true, splitNumber: 3,
          axisLabel: { color: foreground, formatter: (value: number) => axisMoney.format(value) },
          splitLine: { lineStyle: { color: border } },
        },
        series: [{
          name: "收盘权益", type: "line", symbol: "circle", symbolSize: 7,
          lineStyle: { color: primary, width: 2.5 },
          itemStyle: { color: primary },
          data: points.map((point) => Number(point.total_equity)),
          markArea: episodeDates.length > 1 ? {
            silent: true,
            itemStyle: { color: primary, opacity: 0.12 },
            label: { show: false },
            data: [[{ xAxis: episodeDates[0] }, { xAxis: episodeDates[episodeDates.length - 1] }]],
          } : undefined,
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
  }, [points, episode]);
  return failed ? (
    <p className="text-sm text-muted-foreground">净值图暂不可用，可用逐日表核对同一批数据。</p>
  ) : <div ref={ref} data-slot="backtest-equity-chart" className="h-56 w-full min-w-0 border-border text-primary" aria-hidden="true" />;
}
