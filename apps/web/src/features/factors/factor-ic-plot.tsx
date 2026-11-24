"use client";

import { ScatterChart } from "echarts/charts";
import { GridComponent, TitleComponent, TooltipComponent } from "echarts/components";
import { init, use as registerChartModules } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useRef, useState } from "react";

import type { FactorICPoint } from "@/types/program-run";

registerChartModules([ScatterChart, GridComponent, TitleComponent, TooltipComponent, SVGRenderer]);

export function FactorICPlot({ dates, points }: { dates: string[]; points: FactorICPoint[] }) {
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
      const color = (token: string, fallback: string) => {
        const channels = style.getPropertyValue(token).trim();
        return channels ? `hsl(${channels})` : fallback;
      };
      const foreground = color("--foreground", "#172033");
      const muted = color("--muted-foreground", "#52647c");
      const primary = color("--primary", "#125fb0");
      const border = color("--border", "#ccd6e3");
      const metrics = [
        { key: "ic", label: "IC", top: 4, color: primary, symbol: "circle" },
        { key: "rank_ic", label: "Rank IC", top: 155, color: muted, symbol: "diamond" },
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
          name: label, type: "scatter", xAxisIndex: index, yAxisIndex: index, symbol, symbolSize: 10,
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
  }, [dates, points]);
  return failed ? (
    <p className="text-sm text-muted-foreground">图表暂不可用，可在下方明细核对逐截面 IC。</p>
  ) : <div ref={ref} className="h-[19rem] w-full" aria-hidden="true" />;
}
