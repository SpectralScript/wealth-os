"use client";

import { BarChart, LineChart } from "echarts/charts";
import { GridComponent, LegendComponent, TooltipComponent } from "echarts/components";
import { init, use as registerChartModules } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useRef, useState } from "react";

import { EmptyState } from "@/components/ui/feedback-state";
import { echartsThemeColor } from "@/lib/echarts-theme";
import type { OpenApiSchemas } from "@/types/openapi.generated";

registerChartModules([BarChart, LineChart, GridComponent, LegendComponent, TooltipComponent, SVGRenderer]);

type Point = OpenApiSchemas["MarketSentimentPointRead"];

export function MarketSentimentChart({ days, rows, group }: {
  days: readonly string[]; rows: readonly Point[]; group: string;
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
      const color = (token: string) => echartsThemeColor(style, token);
      const byDate = new Map(rows.map((row) => [row.trade_date, row.groups[group]]));
      chart.setOption({
        animation: false,
        textStyle: { color: color("--muted-foreground"), fontFamily: style.fontFamily },
        grid: { left: 46, right: 47, top: 55, bottom: 30 },
        legend: { top: 4, textStyle: { color: color("--muted-foreground") } },
        tooltip: { trigger: "axis", renderMode: "richText", confine: true },
        xAxis: {
          type: "category", data: days, axisTick: { show: false },
          axisLabel: { hideOverlap: true, formatter: (value: string) => value.slice(5) },
          axisLine: { lineStyle: { color: color("--border") } },
        },
        yAxis: [
          { type: "value", name: "家", minInterval: 1, splitNumber: 4, splitLine: { lineStyle: { color: color("--border") } } },
          { type: "value", name: "收益", axisLabel: { formatter: "{value}%" }, splitLine: { show: false } },
        ],
        series: [
          {
            type: "bar", name: "收盘涨停", barMaxWidth: 13, itemStyle: { color: color("--danger"), opacity: 0.65 },
            data: days.map((day) => byDate.get(day)?.sealed ?? null),
          },
          {
            type: "bar", name: "收盘跌停", barMaxWidth: 13, itemStyle: { color: color("--success"), opacity: 0.65 },
            data: days.map((day) => byDate.get(day)?.limit_down ?? null),
          },
          {
            type: "line", name: "昨日涨停溢价", yAxisIndex: 1, showSymbol: false, connectNulls: false,
            itemStyle: { color: color("--primary") }, lineStyle: { width: 2 },
            data: days.map((day) => {
              const premium = byDate.get(day)?.sealed_return?.mean;
              return premium == null ? null : premium * 100;
            }),
            tooltip: { valueFormatter: (value: unknown) => typeof value === "number" ? `${value.toFixed(2)}%` : "—" },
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
  }, [days, rows, group]);

  return failed ? <EmptyState title="情绪图表暂不可用">可展开历史明细查看数值。</EmptyState> :
    <div ref={ref} role="region" aria-label="涨跌停家数与接力收益历史图" className="h-64 w-full min-w-0 sm:h-72" />;
}
