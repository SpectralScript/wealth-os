"use client";

import { ScatterChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import { init, use as registerChartModules } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useRef, useState } from "react";

import type { OpenApiSchemas } from "@/types/openapi.generated";

registerChartModules([ScatterChart, GridComponent, TooltipComponent, SVGRenderer]);

export type FactorPlotMode = "distribution" | "time";

export function FactorValuePlot({ rows, mode, unit }: {
  rows: OpenApiSchemas["FactorValueRowRead"][];
  mode: FactorPlotMode;
  unit: string | null;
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
      const primary = color("--primary", "#125fb0");
      const border = color("--border", "#ccd6e3");
      const distribution = mode === "distribution";
      const dates = [...new Set(rows.map((row) => row.sample_date))];
      const symbols = [...new Set(rows.map((row) => row.entity_id))];
      const valueAxis = {
        type: "value" as const,
        scale: true,
        splitNumber: 4,
        splitLine: { lineStyle: { color: border } },
        axisLabel: { formatter: (value: number) => Number(value.toPrecision(5)).toString() },
      };
      chart.setOption({
        animation: false,
        textStyle: { color: foreground, fontFamily: "inherit" },
        grid: { left: distribution ? 91 : 72, right: 24, top: 14, bottom: 33 },
        tooltip: { trigger: "item", renderMode: "richText", confine: true },
        xAxis: distribution ? valueAxis : {
          type: "category", data: dates, axisLabel: { hideOverlap: true, formatter: (date: string) => date.slice(5) },
        },
        yAxis: distribution ? { type: "category", data: symbols } : valueAxis,
        series: [{
          type: "scatter", symbolSize: 9, itemStyle: { color: primary, opacity: 0.84 },
          data: rows.flatMap(({ sample_date, entity_id, value }) => value == null ? [] : [{
            name: `${sample_date} · ${entity_id} · ${value}${unit ? ` ${unit}` : ""}`,
            value: distribution ? [value, entity_id] : [sample_date, value],
          }]),
          tooltip: { formatter: "{b}" },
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
  }, [rows, mode, unit]);
  return failed ? <p className="text-sm text-muted-foreground">图表暂不可用，可在下方明细查看同一组因子值。</p> :
    <div ref={ref} className="h-48 w-full" aria-hidden="true" />;
}
