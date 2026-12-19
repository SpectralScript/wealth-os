"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { ScatterChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import { init, use as registerChartModules } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useMemo, useRef, useState } from "react";

import { EmptyState } from "@/components/ui/feedback-state";
import type { ChartDateRange } from "@/features/metrics/chart-date-range";
import { factorHistoryUnit } from "@/features/metrics/fixed-factor-history";
import type { IndicatorHistoryControls } from "@/features/metrics/indicator-timeline";
import { MetricSeriesChart } from "@/features/metrics/metric-series-chart";
import type { MetricPlotSeries } from "@/features/metrics/metric-series";
import { echartsThemeColor, financialTooltip } from "@/lib/echarts-theme";
import type { OpenApiSchemas } from "@/types/openapi.generated";

registerChartModules([ScatterChart, GridComponent, TooltipComponent, SVGRenderer]);

export type FactorPlotMode = "distribution" | "time";
type ValueRow = Pick<OpenApiSchemas["FactorValueRowRead"], "sample_date" | "entity_id" | "value">;
export type FactorPlotLine = { name: string; rows: ValueRow[]; unit?: string | null };

export function FactorValuePlot({ rows, mode, unit, lines, range, history, pointsScale }: {
  rows: ValueRow[];
  mode: FactorPlotMode;
  unit: string | null;
  lines?: FactorPlotLine[];
  range: ChartDateRange;
  pointsScale?: boolean;
  history?: IndicatorHistoryControls;
}) {
  if (mode === "distribution") return <FactorDistribution rows={rows} unit={unit} />;
  return <FactorTimeSeries rows={rows} unit={unit} lines={lines} range={range} history={history} pointsScale={pointsScale} />;
}

function FactorTimeSeries({ rows, unit, lines, range, history, pointsScale }: {
  rows: ValueRow[]; unit: string | null; lines?: FactorPlotLine[]; range: ChartDateRange; pointsScale?: boolean; history?: IndicatorHistoryControls;
}) {
  const stockLabel = useStockLabel();
  const plots = useMemo(() => {
    const symbols = [...new Set(rows.map((row) => row.entity_id))];
    const dates = [...new Set(rows.map((row) => row.sample_date))].sort();
    const sources = lines ?? [{ name: "因子值", rows, unit }];
    const visible = new Set(rows.map((row) => `${row.sample_date}:${row.entity_id}`));
    return sources.flatMap((line) => {
      const byKey = new Map(line.rows.map((row) => [`${row.sample_date}:${row.entity_id}`, row.value]));
      return symbols.flatMap((symbol): MetricPlotSeries[] => {
        const points = dates.map((date): [string, number | null] => {
          const key = `${date}:${symbol}`;
          return [date, visible.has(key) ? byKey.get(key) ?? null : null];
        });
        if (!points.some(([, value]) => value != null)) return [];
        const name = `${stockLabel(symbol)} · ${line.name}`;
        return [{
          id: `${symbol} · ${line.name}`, name, ...factorHistoryUnit(line.unit ?? unit), points, chart: "line",
          bounds: pointsScale && (line.unit ?? unit) === unit ? [0, 100] : undefined,
        }];
      });
    });
  }, [rows, lines, unit, pointsScale, stockLabel]);
  return <MetricSeriesChart label="因子时间图表" plots={plots} range={range} history={history} />;
}

function FactorDistribution({ rows, unit }: { rows: ValueRow[]; unit: string | null }) {
  const stockLabel = useStockLabel();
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
      chart.setOption({
        animation: false,
        textStyle: { color: color("--foreground"), fontFamily: style.fontFamily },
        grid: { left: 91, right: 24, top: 14, bottom: 33 },
        tooltip: { trigger: "item", ...financialTooltip(style) },
        xAxis: {
          type: "value", scale: true, splitNumber: 4,
          splitLine: { lineStyle: { color: color("--border") } },
          axisLabel: { formatter: (value: number) => Number(value.toPrecision(5)).toString() },
        },
        yAxis: { type: "category", axisLabel: { formatter: (code: string) => stockLabel(code).replace(" · ", "\n"), hideOverlap: true }, data: [...new Set(rows.map((row) => row.entity_id))] },
        series: [{
          type: "scatter", symbolSize: 9, itemStyle: { color: color("--primary"), opacity: 0.84 },
          data: rows.flatMap(({ sample_date, entity_id, value }) => value == null ? [] : [{
            name: `${sample_date} · ${stockLabel(entity_id)} · ${value}${unit ? ` ${unit}` : ""}`, value: [value, entity_id],
          }]),
          tooltip: { formatter: "{b}" },
        }],
      });
      observer = new ResizeObserver(() => chart?.resize());
      observer.observe(node);
      setFailed(false);
    } catch {
      setFailed(true);
    }
    return () => {
      observer?.disconnect();
      chart?.dispose();
    };
  }, [rows, unit, stockLabel]);
  return <>
    <div ref={ref} className="h-52 w-full" hidden={failed} role="region" aria-label="固定因子分布图表" />
    {failed ? <EmptyState title="图表暂不可用">可在下方明细查看同一组因子值。</EmptyState> : null}
  </>;
}
