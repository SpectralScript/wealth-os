"use client";

import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { WorkspaceSplit } from "@/components/layout/page-layout";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { TableCell, TableHead, TableRow } from "@/components/ui/table";
import { DataTable } from "@/components/ui/data-table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { MetricHistoryButton, type HistoryMetric } from "@/features/metrics/metric-history";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import type { MarketDetailTab } from "./instrument-market-dialog";
import type { MarketInstrumentTarget } from "./instrument-market-panels";
import { formatMarketNumber, formatMarketPercent, marketTone } from "./market-monitor-client";
import { accStates, formatTrendAcceleration, formatTrendSlope, maStates, slopeStates } from "./market-trend-presentation";
import { MarketTrendQualityMatrix } from "./market-trend-quality-matrix";

type Direction = OpenApiSchemas["MarketDirectionRead"];
type IndexRow = OpenApiSchemas["MarketDirectionRowRead"];
type Comparison = OpenApiSchemas["MarketDirectionComparisonRead"];
const slopes = [5, 20, 60];
const movingAverages = [5, 10, 20, 60, 120, 250];
const periods = [1, 5, 20];
export type MarketDirectionView = "direction" | "averages" | "quality";

export function MarketDirectionPanel({ data, pending, error, retry, onOpen, view, onViewChange }: {
  data?: Direction; pending: boolean; error: boolean; retry: () => void;
  onOpen: (target: MarketInstrumentTarget, tab?: MarketDetailTab) => void;
  view: MarketDirectionView;
  onViewChange: (view: MarketDirectionView) => void;
}) {
  const rows = data?.rows ?? [];
  const benchmarks = rows.filter((row) => row.segment !== "sector");
  const sectors = rows.filter((row) => row.segment === "sector");
  const loading = pending || data?.status === "loading";
  return <section aria-labelledby="market-direction-title" className="grid min-w-0 grid-cols-1 gap-3">
    <header className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
      <h2 id="market-direction-title" className="scroll-mt-24 text-base font-semibold">市场趋势</h2>
      {data?.trade_date ? <p className="text-xs text-muted-foreground">{data.trade_date} 收盘</p> : null}
    </header>
    {!rows.length ? <Card><CardContent className="p-4">
      {loading ? <LoadingState>正在读取指数趋势…</LoadingState> :
        <EmptyState title="暂无可用的指数趋势"
          action={<Button variant="outline" size="sm" onClick={retry}>重试</Button>} />}
    </CardContent></Card> : <>
      {loading || error || data?.status === "unavailable" ? <p className="text-sm text-muted-foreground" role="status">
        {loading ? "正在更新趋势，暂显示上次结果。" : "趋势更新失败，显示已有数据。"}
      </p> : null}
      <WorkspaceSplit columns="chart">
        <Card className="min-w-0">
          <Tabs value={view} onValueChange={value => onViewChange(value as MarketDirectionView)} className="min-w-0">
            <CardHeader className="flex-row flex-wrap items-center justify-between gap-2 px-4 py-3">
              <CardTitle asChild className="text-sm"><h3>主要指数</h3></CardTitle>
              <TabsList aria-label="指数趋势指标" className="h-auto flex-wrap">
                <TabsTrigger value="direction" className="text-xs">斜率与加速度</TabsTrigger>
                <TabsTrigger value="averages" className="text-xs">均线</TabsTrigger>
                <TabsTrigger value="quality" className="text-xs">趋势质量</TabsTrigger>
              </TabsList>
            </CardHeader>
            <TabsContent value="direction" className="mt-0">
              <DirectionTable rows={benchmarks} onOpen={onOpen} />
              <SectorDetails rows={sectors} onOpen={onOpen} />
              <p className="px-4 pb-3 pt-2 text-xs text-muted-foreground">
                斜率为拟合日均变化，ACC 为 5 日与 20 日斜率之差。
              </p>
            </TabsContent>
            <TabsContent value="averages" className="mt-0">
              <DirectionTable rows={benchmarks} onOpen={onOpen} averages />
              <SectorDetails rows={sectors} onOpen={onOpen} averages />
              <p className="px-4 pb-3 pt-2 text-xs text-muted-foreground">可用历史不足时，对应均线留空。</p>
            </TabsContent>
            <TabsContent value="quality" forceMount className="mt-0 data-[state=inactive]:hidden">
              <MarketTrendQualityMatrix benchmarks={benchmarks} sectors={sectors} onOpen={(row) => onOpen(row, "metrics")} />
            </TabsContent>
          </Tabs>
        </Card>
        <MarketReturnComparison comparisons={data?.comparisons ?? []} />
      </WorkspaceSplit>
    </>}
  </section>;
}

type TableProps = { rows: readonly IndexRow[]; onOpen: (target: MarketInstrumentTarget) => void; averages?: boolean };

function SectorDetails(props: TableProps) {
  return props.rows.length ? <details className="min-w-0 border-t border-border pt-2">
    <summary className="mx-4 mb-2 cursor-pointer text-xs font-medium">行业与主题指数</summary>
    <DirectionTable {...props} label="行业与主题指数" />
  </details> : null;
}

function directionHistory(row: IndexRow, metric: HistoryMetric, value: string) {
  const subject = row.trade_date && row.kind === "index"
    ? { scope: "price" as const, kind: row.kind, name: row.name, symbol: row.symbol, asOf: row.trade_date }
    : undefined;
  return <MetricHistoryButton subject={subject} metric={metric}>{value}</MetricHistoryButton>;
}

function DirectionTable({ rows, onOpen, averages = false, label = "主要指数" }: TableProps & { label?: string }) {
  return <DataTable<IndexRow> key={String(averages)} aria-label={`${label}${averages ? "均线" : "斜率与加速度"}`} scrollLabel={`${label}表格滚动区`}
    className={averages ? "min-w-[38rem]" : "min-w-[32rem]"} rows={rows} pageSize={15} columns={[
      { label: "指数", value: row => row.name, className: "sticky left-0 z-[1] border-r bg-muted pl-4" },
      ...(averages ? movingAverages.map(window => ({
        label: `MA${window}`, value: (row: IndexRow) => row.trend?.moving_averages[window], className: "text-right",
      })) : [
        ...slopes.map(window => ({
          label: `Slope${window}`, value: (row: IndexRow) => row.trend?.slopes[window], className: "text-right",
        })),
        { label: "ACC（百分点）", value: (row: IndexRow) => row.trend?.acceleration, className: "text-right" },
      ]),
      { label: averages ? "均线状态" : "趋势状态", value: ({ trend }) => averages ?
        trend?.ma_alignment && maStates[trend.ma_alignment] : trend?.slope_regime && slopeStates[trend.slope_regime], className: "pr-4" },
    ]}>
    {shown => shown.map(row => {
      const trend = row.trend;
      const maState = trend?.ma_alignment && maStates[trend.ma_alignment];
      const slopeState = trend?.slope_regime && slopeStates[trend.slope_regime];
      const accState = trend?.acceleration_regime && accStates[trend.acceleration_regime];
      return <TableRow key={row.symbol} className="tabular-nums">
        <TableHead scope="row" className="sticky left-0 z-[1] w-32 border-r bg-card py-2 pl-4">
          <Button variant="link" className="h-auto whitespace-normal p-0 text-left text-foreground" size="sm"
            onClick={() => onOpen(row)}>{row.name}</Button>
          {row.status !== "ok" ? <span className="block text-xs text-muted-foreground">
            {row.trade_date ? `${row.trade_date} · 延迟` : row.status === "unconfigured" ? "待配置数据源" : "暂无数据"}
          </span> : null}
        </TableHead>
        {averages ? movingAverages.map((window) => <TableCell key={window} className="text-right">
          {directionHistory(row, { key: `ma${window}`, label: `${window} 日均线`, unit: "number" }, formatMarketNumber(trend?.moving_averages[window] ?? null))}
        </TableCell>) : <>
          {slopes.map((window) => {
            const value = trend?.slopes[window] ?? null;
            return <TableCell key={window} className={cn("text-right", marketTone(value))}>
              {directionHistory(row, { key: `slope${window}`, label: `${window} 日趋势斜率`, unit: "percent" }, value == null ? "—" : formatTrendSlope(value))}
            </TableCell>;
          })}
          <TableCell className={cn("text-right", marketTone(trend?.acceleration ?? null))}>
            {directionHistory(row, { key: "acceleration", label: "趋势加速度", unit: "points" }, trend?.acceleration == null ? "—" : formatTrendAcceleration(trend.acceleration))}
          </TableCell>
        </>}
        <TableCell className="pr-4">
          <span className="text-xs font-medium">{(averages ? maState : slopeState) || "—"}</span>
          {averages ? trend?.ma_repair ? <span className="block text-xs text-muted-foreground">短期修复</span> : null :
            accState ? <span className="block text-xs text-muted-foreground">{accState}</span> : null}
        </TableCell>
      </TableRow>;
    })}
  </DataTable>;
}

function MarketReturnComparison({ comparisons }: { comparisons: readonly Comparison[] }) {
  const fieldId = useId();
  const [symbol, setSymbol] = useState<string>();
  const selected = comparisons.find((item) => item.symbol === symbol) ??
    comparisons.find((item) => item.trade_date) ?? comparisons[0];
  return <Card className="min-w-0">
    <CardHeader className="gap-3 px-4 py-3">
      <CardTitle asChild className="text-sm"><h3>宽基与等权对照</h3></CardTitle>
      {selected ? <FieldGroup><Field orientation="horizontal" className="justify-between gap-2">
        <FieldLabel htmlFor={fieldId} className="shrink-0">比较基准</FieldLabel>
        <Select value={selected.symbol} onValueChange={setSymbol}>
          <SelectTrigger id={fieldId} className="h-8 w-auto"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>
            {comparisons.map((item) => <SelectItem key={item.symbol} value={item.symbol}>{item.name}</SelectItem>)}
          </SelectGroup></SelectContent>
        </Select>
      </Field></FieldGroup> : null}
    </CardHeader>
    {selected?.trade_date ? <>
      <p className="px-4 pb-2 text-xs text-muted-foreground">共同交易日截至 {selected.trade_date}</p>
      <DataTable aria-label="宽基和等权的同期累计收益" rows={periods}
        columns={[
          { label: "周期", value: r => Number(r), className: "pl-4" },
          { label: "宽基", value: r => selected.windows[r]?.benchmark_return, className: "text-right" },
          { label: "全市场等权", value: r => selected.windows[r]?.equal_weight_return, className: "text-right" },
          { label: "收益差", value: r => selected.windows[r]?.spread, className: "pr-4 text-right" },
        ]}>
        {(shown) => shown.map((period) => {
            const window = selected.windows[period];
            return <TableRow key={period} className="tabular-nums">
              <TableHead scope="row" className="pl-4">{period} 日</TableHead>
              <TableCell className={cn("text-right", marketTone(window?.benchmark_return ?? null))}>
                {formatMarketPercent(window?.benchmark_return ?? null)}
              </TableCell>
              <TableCell className={cn("text-right", marketTone(window?.equal_weight_return ?? null))}>
                {formatMarketPercent(window?.equal_weight_return ?? null)}
              </TableCell>
              <TableCell className="pr-4 text-right font-medium">
                {window ? formatMarketNumber(window.spread * 100, true) : "—"}
                {window?.opposite_directions ? <span className="block text-xs font-normal text-muted-foreground">方向背离</span> : null}
              </TableCell>
            </TableRow>;
          })}
      </DataTable>
      <p className="px-4 pb-3 pt-2 text-xs text-muted-foreground">收益差为等权减宽基，单位为百分点。</p>
    </> : <CardContent className="p-4 pt-0"><EmptyState title="没有日期一致的历史行情" /></CardContent>}
  </Card>;
}
