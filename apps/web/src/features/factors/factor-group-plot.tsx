"use client";

import { BarChart } from "echarts/charts";
import { GridComponent, LegendComponent, TooltipComponent } from "echarts/components";
import { init, use as registerChartModules } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useRef, useState } from "react";

import type { FactorGroupPoint } from "@/types/program-run";
import { formatGroupReturn, groupLabel } from "./factor-group-format";

registerChartModules([BarChart, GridComponent, LegendComponent, TooltipComponent, SVGRenderer]);

export function FactorGroupPlot({ rows, groupIds }: {
  rows: { date: string; returns: FactorGroupPoint | null }[];
  groupIds: string[];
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
      const color = (token: string, fallback: string) => {
        const channels = style.getPropertyValue(token).trim();
        return channels ? `hsl(${channels})` : fallback;
      };
      const foreground = color("--foreground", "#172033");
      const theme = [color("--muted-foreground", "#64748b"), color("--primary", "#125fb0")];
      const border = color("--border", "#ccd6e3");
      chart.setOption({
        animation: false,
        color: theme,
        textStyle: { color: foreground, fontFamily: "inherit" },
        grid: { left: 68, right: 18, top: 38, bottom: 29 },
        legend: { selectedMode: false, left: 2, top: 4, textStyle: { color: foreground } },
        tooltip: { trigger: "item", renderMode: "richText", confine: true },
        xAxis: {
          type: "category", data: rows.map(({ date }) => date),
          axisLabel: { hideOverlap: true, formatter: (date: string) => date.slice(5) },
          axisLine: { onZero: true, lineStyle: { color: foreground } },
        },
        yAxis: {
          type: "value", scale: false,
          axisLabel: { formatter: (value: number) => formatGroupReturn(value) },
          splitLine: { lineStyle: { color: border } },
        },
        series: groupIds.map((group) => {
          const label = groupLabel(group, String(groupIds.length));
          return {
            name: label, type: "bar", barMaxWidth: 48,
            data: rows.map(({ date, returns }) => {
              const value = returns?.returns_by_group[group];
              return value == null ? null : { value, name: `${date} · ${label} · ${formatGroupReturn(value)}` };
            }),
            tooltip: { formatter: "{b}" },
          };
        }),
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
  }, [rows, groupIds]);
  return failed ? (
    <p className="text-sm text-muted-foreground">图表暂不可用，可在下方明细核对分组毛收益。</p>
  ) : <div ref={ref} className="h-56 w-full" aria-hidden="true" />;
}
