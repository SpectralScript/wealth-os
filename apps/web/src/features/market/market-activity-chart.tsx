"use client";

import { BarChart, LineChart } from "echarts/charts";
import { GridComponent, LegendComponent, MarkLineComponent, TooltipComponent } from "echarts/components";
import { init, use as registerChartModules } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useRef, useState } from "react";

import { EmptyState } from "@/components/ui/feedback-state";
import { echartsThemeColor } from "@/lib/echarts-theme";
import type { OpenApiSchemas } from "@/types/openapi.generated";

registerChartModules([BarChart, LineChart, GridComponent, LegendComponent, MarkLineComponent, TooltipComponent, SVGRenderer]);

type Point = OpenApiSchemas["MarketActivityPointRead"];

export function MarketActivityChart({ days, rows }: { days: readonly string[]; rows: readonly Point[] }) {
  const element = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const node = element.current;
    if (!node) return;
    let chart: ReturnType<typeof init> | undefined;
    let observer: ResizeObserver | undefined;
    try {
      chart = init(node, undefined, { renderer: "svg" });
      const style = getComputedStyle(node);
      const color = (token: string) => echartsThemeColor(style, token);
      const byDay = new Map(rows.map((row) => [row.trade_date, row]));
      const display = (value: unknown, unit: string) => typeof value === "number" ? `${value.toFixed(2)} ${unit}` : "—";
      chart.setOption({
        animation: false,
        textStyle: { color: color("--muted-foreground"), fontFamily: style.fontFamily },
        grid: { left: 52, right: 44, bottom: 32, top: 52 },
        legend: { top: 4, left: "center", textStyle: { color: color("--muted-foreground") } },
        tooltip: { trigger: "axis", renderMode: "richText", confine: true },
        xAxis: {
          type: "category", data: days, axisTick: { show: false },
          axisLabel: { hideOverlap: true, formatter: (day: string) => day.slice(5) },
          axisLine: { lineStyle: { color: color("--border") } },
        },
        yAxis: [
          { type: "value", name: "万亿元", splitNumber: 4, splitLine: { lineStyle: { color: color("--border") } } },
          { type: "value", name: "倍", min: 0, splitNumber: 4, splitLine: { show: false } },
        ],
        series: [
          {
            type: "bar", name: "成交额", barMaxWidth: 16, itemStyle: { color: color("--primary"), opacity: 0.5 },
            data: days.map((day) => { const point = byDay.get(day); return point ? point.amount_cny / 1e12 : null; }),
            tooltip: { valueFormatter: (value: unknown) => display(value, "万亿元") },
          },
          {
            type: "line", name: "VR20", yAxisIndex: 1, showSymbol: false, connectNulls: false,
            itemStyle: { color: "#168578" }, lineStyle: { width: 2 },
            data: days.map((day) => byDay.get(day)?.vr20 ?? null),
            markLine: { symbol: "none", silent: true, label: { show: false }, data: [{ yAxis: 1 }] },
            tooltip: { valueFormatter: (value: unknown) => display(value, "倍") },
          },
        ],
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
  }, [days, rows]);

  return failed ? <EmptyState title="成交图表暂不可用">可展开历史日线查看数值。</EmptyState> :
    <div ref={element} role="region" aria-label="成交额与 VR20 历史图" className="h-64 w-full min-w-0 sm:h-72" />;
}
