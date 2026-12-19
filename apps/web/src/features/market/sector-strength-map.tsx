"use client";

import { ScatterChart } from "echarts/charts";
import { GridComponent, MarkLineComponent, TooltipComponent } from "echarts/components";
import { init, use as registerChartModules, type EChartsCoreOption } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import { Fact } from "@/components/ui/fact-grid";
import { Field, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { echartsThemeColor, financialTooltip } from "@/lib/echarts-theme";

import { formatMarketNumber, formatMarketPercent } from "./market-monitor-client";

registerChartModules([ScatterChart, GridComponent, MarkLineComponent, TooltipComponent, SVGRenderer]);

type Point = { id: string; name: string; absolute: number; excess: number };
const excessText = (value: number) => `${formatMarketNumber(value * 100, true)} 个百分点`;

export function SectorStrengthMap({ points, total, period, tradeDate, onOpen, logRelative = false, renderAction }: {
  points: readonly Point[]; total: number; period: string; tradeDate: string; onOpen?: (id: string) => void;
  logRelative?: boolean; renderAction?: (id: string) => ReactNode;
}) {
  const id = useId();
  const [selection, setSelection] = useState("");
  const active = points.find((point) => point.id === selection) ?? points[0];
  const advancing = points.filter((point) => point.absolute > 0).length;
  const leading = points.filter((point) => point.excess > 0).length;
  const both = points.filter((point) => point.absolute > 0 && point.excess > 0).length;
  if (!active) return <div className="p-4"><EmptyState title="暂无同日的有效收益配对">可在表格中查看现有数据和行情日期。</EmptyState></div>;
  return <section aria-label="绝对收益与超额收益分布" className="grid min-w-0 gap-3 p-4">
    <InlineGroup align="stretch" justify="between">
      <div>
        <h3 className="text-sm font-semibold">{period} 日收益分布</h3>
        <p className="text-xs text-muted-foreground">同日 {points.length} / {total} 个有效 · {tradeDate} 收盘 · 超额基准为中证全指</p>
      </div>
      <dl className="flex flex-wrap gap-x-5 gap-y-2">
        <Fact label="绝对上涨">{advancing}</Fact>
        <Fact label="跑赢基准">{leading}</Fact>
        <Fact label="同时上涨且跑赢">{both}</Fact>
      </dl>
    </InlineGroup>
    <Card variant="inset"><ScatterPlot points={points} active={active.id} choose={setSelection} logRelative={logRelative} /></Card>
    <div className="grid min-w-0 gap-3 border-t pt-3 sm:grid-cols-[minmax(9rem,1fr)_minmax(0,1.5fr)_auto] sm:items-end">
      <Field className="gap-1">
        <FieldLabel htmlFor={id}>查看板块</FieldLabel>
        <Select value={active.id} onValueChange={setSelection}>
          <SelectTrigger className="w-full" id={id}><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{points.map((point) =>
            <SelectItem key={point.id} value={point.id}>{point.name}</SelectItem>)}</SelectGroup></SelectContent>
        </Select>
      </Field>
      <dl className="grid grid-cols-2 gap-3">
        <Fact label="绝对收益">{formatMarketPercent(active.absolute)}</Fact>
        <Fact label={logRelative ? "相对强度（对数收益差）" : "较中证全指超额"}>
          {logRelative ? formatMarketPercent(active.excess) : excessText(active.excess)}
        </Fact>
      </dl>
      {onOpen ? <Button type="button" variant="outline" size="sm" onClick={() => onOpen(active.id)}>打开板块行情</Button>
        : renderAction?.(active.id)}
    </div>
  </section>;
}

function ScatterPlot({ points, active, choose, logRelative }: {
  points: readonly Point[]; active: string; choose: (id: string) => void; logRelative: boolean;
}) {
  const element = useRef<HTMLDivElement>(null);
  const chartRef = useRef<ReturnType<typeof init> | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const node = element.current;
    if (!node || navigator.userAgent.includes("jsdom")) return;
    let chart: ReturnType<typeof init> | undefined;
    let resize: ResizeObserver | undefined;
    try {
      chart = init(node, undefined, { renderer: "svg" });
      chartRef.current = chart;
      const handleChart = chart;
      handleChart.on("click", ({ data }) => {
        if (data && typeof data === "object" && "id" in data && typeof data.id === "string") choose(data.id);
      });
      resize = new ResizeObserver(() => handleChart.resize());
      resize.observe(node);
    } catch {
      setFailed(true);
    }
    return () => { resize?.disconnect(); chart?.dispose(); chartRef.current = null; };
  }, [choose]);
  useEffect(() => {
    const node = element.current;
    const chart = chartRef.current;
    if (!node || !chart) return;
    const render = () => {
      const style = getComputedStyle(node);
      const color = (name: string) => echartsThemeColor(style, name);
      const pad = (values: number[]) => {
        const maximum = Math.max(...values.map(Math.abs), 0.5) * 1.15;
        const step = 10 ** Math.floor(Math.log10(maximum)) / 2;
        return Math.ceil(maximum / step) * step;
      };
      const xLimit = pad(points.map(({ absolute }) => absolute * 100));
      const yLimit = pad(points.map(({ excess }) => excess * 100));
      const yTitle = logRelative ? "相对强度（%）" : "超额（百分点）";
      const option: EChartsCoreOption = {
        animation: false,
        textStyle: { color: color("--muted-foreground"), fontFamily: style.fontFamily },
        grid: { left: 58, right: 20, top: 26, bottom: 43 },
        tooltip: { trigger: "item", ...financialTooltip(style) },
        xAxis: { type: "value", name: "绝对收益（%）", nameLocation: "middle", nameGap: 27,
          min: -xLimit, max: xLimit, interval: xLimit / 2, axisLine: { onZero: false }, axisLabel: { formatter: (value: number) => formatMarketNumber(value) },
          splitLine: { lineStyle: { color: color("--border") } } },
        yAxis: { type: "value", name: yTitle, min: -yLimit, max: yLimit, interval: yLimit / 2, axisLine: { onZero: false },
          axisLabel: { formatter: (value: number) => formatMarketNumber(value) },
          splitLine: { lineStyle: { color: color("--border") } } },
        series: [{
          type: "scatter",
          dimensions: ["绝对收益（%）", yTitle],
          symbolSize: 9,
          markLine: { silent: true, symbol: "none", label: { show: false },
            lineStyle: { color: color("--muted-foreground"), type: "dashed" }, data: [{ xAxis: 0 }, { yAxis: 0 }] },
          data: points.map(({ id, name, absolute, excess }) => ({
            id, name, value: [absolute * 100, excess * 100], symbolSize: active === id ? 13 : 8,
            itemStyle: { opacity: active === id ? 1 : 0.72, color: color(active === id ? "--primary" : "--chart-2") },
            ...(active === id ? { label: { show: true, position: absolute >= 0 ? "left" : "right",
              color: color("--foreground"), formatter: "{b}" } } : {}),
          })),
        }],
      };
      chart.setOption(option, { notMerge: true });
    };
    render();
    const theme = new MutationObserver(render);
    theme.observe(document.documentElement, { attributes: true, attributeFilter: ["class", "data-theme"] });
    return () => theme.disconnect();
  }, [points, active, logRelative]);
  return failed ? <EmptyState title="分布图暂不可用">可使用下方选择框查看板块数据。</EmptyState> :
    <div ref={element} className="h-56 min-w-0 sm:h-72" role="img"
      aria-label={logRelative ? "行业散点图。横轴绝对收益，纵轴相对中证全指的对数收益差，虚线标记零。"
        : "板块散点图。横轴绝对收益，纵轴相对中证全指的超额收益，虚线标记零。"} />;
}
