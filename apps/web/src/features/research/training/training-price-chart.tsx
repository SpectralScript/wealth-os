"use client";

import { LineChart } from "echarts/charts";
import { GridComponent, LegendComponent, TooltipComponent } from "echarts/components";
import { init, use as registerCharts } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useRef } from "react";

import { echartsThemeColor, financialTooltip } from "@/lib/echarts-theme";
import type { OpenApiSchemas } from "@/types/openapi.generated";

registerCharts([LineChart, GridComponent, LegendComponent, TooltipComponent, SVGRenderer]);

type Points = OpenApiSchemas["TrainingPrice"][];

export function TrainingPriceChart({ before, after }: { before: Points; after?: Points }) {
  const container = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const element = container.current;
    if (!element || navigator.userAgent.includes("jsdom")) return;
    const chart = init(element, undefined, { renderer: "svg" });
    const styles = getComputedStyle(document.documentElement);
    const tick = echartsThemeColor(styles, "--muted-foreground", "#64748b");
    const primary = echartsThemeColor(styles, "--primary", "#2563eb");
    const border = echartsThemeColor(styles, "--border", "#cbd5e1");
    const series = [{ name: "当时可见", type: "line" as const, color: primary, data: before.map((row) => [row.session, row.index]) }];
    if (after?.length) {
      const anchor = before.at(-1);
      const points = anchor ? [anchor, ...after] : after;
      series.push({ name: "解封后", type: "line", color: tick, data: points.map((row) => [row.session, row.index]) });
    }
    chart.setOption({
      animation: false, textStyle: { fontFamily: "inherit", color: tick },
      tooltip: { trigger: "axis", ...financialTooltip(styles) },
      legend: { top: 0, textStyle: { color: tick } },
      grid: { left: 46, right: 22, top: 36, bottom: 40 },
      xAxis: { type: "value", minInterval: 1, name: "相对交易日", nameLocation: "middle", nameGap: 28, axisLabel: { color: tick } },
      yAxis: { type: "value", scale: true, axisLabel: { color: tick }, splitLine: { lineStyle: { color: border } } },
      series,
    });
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(element);
    return () => { observer.disconnect(); chart.dispose(); };
  }, [before, after]);
  return <div ref={container} className="h-56 min-w-0" role="img" aria-label={after ? "当时可见和解封后的相对收盘走势" : "当时可见的相对收盘走势"} />;
}
