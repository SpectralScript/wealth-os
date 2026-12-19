"use client";

import { ScatterChart } from "echarts/charts";
import { GridComponent, MarkLineComponent, TooltipComponent } from "echarts/components";
import { init, use as registerChartModules } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useId, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldLabel } from "@/components/ui/field";
import { SelectControl } from "@/components/ui/select-field";
import { echartsThemeColor, financialTooltip } from "@/lib/echarts-theme";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { MarketBoardHeader } from "./market-board-layout";
import { formatMarketPercent, marketTone } from "./market-monitor-client";

registerChartModules([ScatterChart, GridComponent, MarkLineComponent, TooltipComponent, SVGRenderer]);

type Group = OpenApiSchemas["StockClusterMapPoint"];
const horizons = { excess1: "1 日超额", excess5: "5 日超额", excess20: "20 日超额" };
type Horizon = keyof typeof horizons;
const number = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function StockClusterMap({ groups, onOpen }: {
  groups: Group[];
  onOpen: (trigger: HTMLButtonElement, group: Group) => void;
}) {
  const [horizon, setHorizon] = useState<Horizon>("excess5");
  const horizonId = useId();
  const [chosen, setChosen] = useState<string>();
  const [failed, setFailed] = useState(false);
  const element = useRef<HTMLDivElement>(null);
  const chart = useRef<ReturnType<typeof init> | undefined>(undefined);
  const selected = groups.find((item) => item.id === chosen);
  const selectedExcess = selected?.[horizon] ?? null;
  const available = groups.filter((item) => item[horizon] != null).length;
  const hasPoints = available > 0;

  useEffect(() => {
    if (!element.current || !hasPoints) return;
    const node = element.current;
    try {
      const instance = init(node, undefined, { renderer: "svg" });
      chart.current = instance;
      const observer = new ResizeObserver(() => instance.resize());
      observer.observe(node);
      return () => {
        observer.disconnect();
        instance.dispose();
        chart.current = undefined;
      };
    } catch {
      setFailed(true);
    }
  }, [hasPoints]);

  useEffect(() => {
    const instance = chart.current;
    if (!instance || !element.current) return;
    const style = getComputedStyle(element.current);
    const color = (token: string) => echartsThemeColor(style, token);
    const points = groups.flatMap((group) => {
      const excess = group[horizon];
      if (excess == null) return [];
      const active = chosen === group.id;
      return [{
        name: group.name,
        value: [group.correlation, excess, group.member_count],
        groupId: group.id,
        itemStyle: {
          color: color(excess >= 0 ? "--market-rise" : "--market-fall"),
          borderColor: color(active ? "--foreground" : "--background"),
          borderWidth: active ? 2 : 1,
          opacity: active ? 1 : 0.5,
        },
      }];
    });
    instance.setOption({
      animation: false,
      textStyle: { color: color("--muted-foreground") },
      grid: { left: 58, right: 18, top: 18, bottom: 42 },
      tooltip: {
        trigger: "item",
        ...financialTooltip(style),
        formatter: (item: { name: string; value: number[] }) =>
          `${item.name}\n组内相关 ${number.format(item.value[0])} · ${horizons[horizon]} ${formatMarketPercent(item.value[1])}\n成员 ${item.value[2]} 只`,
      },
      xAxis: {
        type: "value", name: "组内相关", nameLocation: "middle", nameGap: 24,
        scale: true, splitNumber: 5,
        axisLabel: { hideOverlap: true, formatter: (value: number) => number.format(value) },
        min: (extent: { min: number }) => Math.max(-1, Math.floor((extent.min - 0.02) * 10) / 10),
        max: (extent: { max: number }) => Math.min(1, Math.ceil((extent.max + 0.02) * 10) / 10),
        splitLine: { lineStyle: { color: color("--border") } },
      },
      yAxis: {
        type: "value", splitNumber: 4,
        axisLabel: { hideOverlap: true, formatter: formatMarketPercent },
        splitLine: { lineStyle: { color: color("--border") } },
      },
      series: [{
        type: "scatter", data: points, symbolSize: (value: number[]) => Math.min(25, 4 * Math.sqrt(value[2])),
        markLine: {
          silent: true, symbol: "none", label: { show: false },
          lineStyle: { color: color("--muted-foreground"), opacity: 0.65, type: "dashed" },
          data: [{ yAxis: 0 }],
        },
        emphasis: { scale: 1.15 },
      }],
    }, { notMerge: true });
    const select = (event: { data?: unknown }) => {
      const point = event.data as { groupId?: string } | undefined;
      if (point?.groupId) setChosen(point.groupId);
    };
    instance.on("click", select);
    return () => { if (!instance.isDisposed()) instance.off("click", select); };
  }, [chosen, groups, horizon]);

  return <Card>
    <MarketBoardHeader title="聚类分布" actions={
      <Field orientation="horizontal" className="w-auto gap-2">
        <FieldLabel htmlFor={horizonId} className="shrink-0">收益窗口</FieldLabel>
        <div className="w-32">
          <SelectControl id={horizonId} value={horizon} options={horizons} onChange={(value) => setHorizon(value as Horizon)} />
        </div>
      </Field>
    } />
    <CardContent className="grid gap-2 py-3">
      <Card asChild variant="inset" className={failed || !available ? "hidden" : undefined}>
        <figure>
          <figcaption className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 pt-2.5 text-xs text-muted-foreground tabular-nums">
            <span className="font-medium text-foreground">{horizons[horizon]}中位数</span>
            <span className="text-market-rise">● 非负</span>
            <span className="text-market-fall">● 负值</span>
            <span>圆点越大，成员越多</span>
          </figcaption>
          <div className="h-44 min-w-0 sm:h-48 xl:h-56" ref={element} role="img"
            aria-label={`各群组的组内相关与${horizons[horizon]}，下方列表提供对应数值`} />
        </figure>
      </Card>
      {!available ? <EmptyState title="该窗口暂无可比收益" /> : failed ? <EmptyState title="散点图暂不可用">可在聚类列表中查看相同数据。</EmptyState> : null}
      {available > 0 && !failed ? <div className="flex min-h-8 flex-wrap items-center justify-between gap-x-4 gap-y-1 text-sm" aria-live="polite">
        {selected ? <>
          <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 tabular-nums">
            <span className="font-medium">{selected.name}</span>
            <span className="text-muted-foreground">{selected.member_count} 只 · 相关 {number.format(selected.correlation)}</span>
            <span className={marketTone(selectedExcess)}>{horizons[horizon]} {formatMarketPercent(selectedExcess)}</span>
          </div>
          <Button variant="outline" type="button" size="sm" aria-haspopup="dialog"
            onClick={(event) => onOpen(event.currentTarget, selected)}>查看群组联动</Button>
        </> : <span className="text-muted-foreground">已绘制 {available}/{groups.length} 个群组。点击圆点查看该组。</span>}
      </div> : null}
    </CardContent>
  </Card>;
}
