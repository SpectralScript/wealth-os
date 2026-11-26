"use client";

import { LineChart, ScatterChart } from "echarts/charts";
import { DataZoomComponent, GridComponent, LegendScrollComponent, TooltipComponent } from "echarts/components";
import { init, use as registerChartModules } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useRef, useState } from "react";

import type { OpenApiSchemas } from "@/types/openapi.generated";

registerChartModules([LineChart, ScatterChart, DataZoomComponent, GridComponent, LegendScrollComponent, TooltipComponent, SVGRenderer]);

export type FactorPlotMode = "distribution" | "time";
type ValueRow = OpenApiSchemas["FactorValueRowRead"];
export type FactorPlotLine = { name: string; rows: ValueRow[]; dashed?: boolean };

export function FactorValuePlot({ rows, mode, unit, lines, pointsScale }: {
  rows: ValueRow[];
  mode: FactorPlotMode;
  unit: string | null;
  lines?: FactorPlotLine[];
  pointsScale?: boolean;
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
        ...(pointsScale ? { min: 0, max: 100 } : { scale: true }),
        splitNumber: 4,
        splitLine: { lineStyle: { color: border } },
        axisLabel: { formatter: (value: number) => Number(value.toPrecision(5)).toString() },
      };
      const useLines = !distribution && lines?.length;
      chart.setOption({
        animation: false,
        textStyle: { color: foreground, fontFamily: "inherit" },
        grid: { left: distribution ? 91 : 72, right: 24, top: useLines ? 46 : 14, bottom: 33 },
        dataZoom: !distribution && dates.length > 10 ? [{ type: "inside", xAxisIndex: 0 }] : undefined,
        // 图例放在绘图区上方，横向翻页给窄屏保留日期轴空间。
        legend: useLines
          ? { type: "scroll", top: 4, left: 4, right: 4, textStyle: { color: foreground } }
          : undefined,
        tooltip: { trigger: useLines ? "axis" : "item", renderMode: "richText", confine: true },
        xAxis: distribution ? valueAxis : {
          type: "category", data: dates, axisLabel: { hideOverlap: true, formatter: (date: string) => date.slice(5) },
        },
        yAxis: distribution ? { type: "category", data: symbols } : valueAxis,
        series: useLines ? lines.flatMap(({ name, rows, dashed }) => {
          const byKey = new Map(rows.map((row) => [`${row.sample_date}:${row.entity_id}`, row.value]));
          return symbols.map((symbol) => ({
            type: "line", name: `${symbol} · ${name}`, symbolSize: 5,
            lineStyle: { type: dashed ? "dashed" : "solid" },
            // 用日期网格对齐，缺值保留为线段断点。
            data: dates.map((date) => byKey.get(`${date}:${symbol}`) ?? null),
            connectNulls: false,
          }));
        }) : [{
          type: "scatter", symbolSize: 9, itemStyle: { color: primary, opacity: 0.84 },
          data: rows.flatMap(({ sample_date, entity_id, value }) => value == null ? [] : [{
            name: `${sample_date} · ${entity_id} · ${value}${unit ? ` ${unit}` : ""}`,
            value: distribution ? [value, entity_id] : [sample_date, value],
          }]),
          tooltip: { formatter: "{b}" },
        }],
      });
      // 缩放后旧指针仍在原像素位置，先清除提示，下次悬停再按新日期定位。
      chart.on("datazoom", () => chart?.dispatchAction({ type: "hideTip" }));
      observer = new ResizeObserver(() => chart?.resize());
      observer.observe(node);
    } catch {
      setFailed(true);
    }
    return () => {
      observer?.disconnect();
      chart?.dispose();
    };
  }, [rows, mode, unit, lines, pointsScale]);
  return failed ? <p className="text-sm text-muted-foreground">图表暂不可用，可在下方明细查看同一组因子值。</p> :
    <div ref={ref} className="h-52 w-full" aria-hidden="true" />;
}
