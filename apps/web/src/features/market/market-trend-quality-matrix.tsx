"use client";

import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import type { MarketInstrumentTarget } from "./instrument-market-panels";
import { marketTone } from "./market-monitor-client";
import { describeRegressionFit, formatTrendQuality, formatTrendSlope } from "./market-trend-presentation";

type IndexRow = OpenApiSchemas["MarketDirectionRowRead"];
const columns = [
  { key: "slopes", label: "斜率（%／日）" },
  { key: "regression_r2", label: "拟合优度 R²" },
  { key: "efficiency_ratio", label: "效率比 ER" },
] as const;
type Metric = (typeof columns)[number]["key"];
type SortOrder = { metric: Metric; direction: "ascending" | "descending" };
const windows = ["5", "20", "60"];

export function MarketTrendQualityMatrix({ benchmarks, sectors, onOpen }: {
  benchmarks: readonly IndexRow[]; sectors: readonly IndexRow[]; onOpen: (target: MarketInstrumentTarget) => void;
}) {
  const id = useId();
  const [period, setPeriod] = useState("20");
  const [risingOnly, setRisingOnly] = useState(false);
  const [sort, setSort] = useState<SortOrder>();

  function changeSort(metric: Metric) {
    setSort((previous) => ({
      metric,
      direction: previous?.metric === metric && previous.direction === "descending" ? "ascending" : "descending",
    }));
  }

  function visibleRows(rows: readonly IndexRow[]) {
    const visible = risingOnly ? rows.filter((row) => (row.trend?.slopes[period] ?? 0) > 0) : rows;
    if (!sort) return visible;
    return [...visible].sort((first, second) => {
      const a = first.trend?.[sort.metric]?.[period];
      const b = second.trend?.[sort.metric]?.[period];
      if (a == null) return b == null ? 0 : 1;
      if (b == null) return -1;
      return sort.direction === "ascending" ? a - b : b - a;
    });
  }

  return <>
    <FieldGroup className="flex-row flex-wrap items-center gap-x-5 gap-y-2 border-y border-border px-4 py-2.5">
      <Field orientation="horizontal" className="w-auto gap-2">
        <FieldLabel htmlFor={`${id}-period`} className="shrink-0">观察周期</FieldLabel>
        <Select value={period} onValueChange={setPeriod}>
          <SelectTrigger className="h-8 w-24" id={`${id}-period`}><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>
            {windows.map((window) => <SelectItem key={window} value={window}>{window} 日</SelectItem>)}
          </SelectGroup></SelectContent>
        </Select>
      </Field>
      <Field orientation="horizontal" className="w-auto gap-2">
        <Checkbox id={`${id}-rising`} checked={risingOnly} onCheckedChange={(value) => setRisingOnly(value === true)} />
        <FieldLabel htmlFor={`${id}-rising`}>仅看正斜率</FieldLabel>
      </Field>
    </FieldGroup>
    <QualityTable rows={visibleRows(benchmarks)} onOpen={onOpen} period={period}
      sort={sort} onSort={changeSort} label="主要指数趋势质量" />
    {sectors.length ? <details className="min-w-0 border-t border-border pt-2">
      <summary className="mx-4 mb-2 cursor-pointer text-xs font-medium">行业与主题指数</summary>
      <QualityTable rows={visibleRows(sectors)} onOpen={onOpen} period={period}
        sort={sort} onSort={changeSort} label="行业与主题指数趋势质量" />
    </details> : null}
    <p className="px-4 pb-3 pt-2 text-xs leading-relaxed text-muted-foreground">
      方向看斜率。R² 衡量对数价格的线性程度，分级仅供描述。ER 越接近 1，价格折返越少。
      窗口完全横盘或样本不足时，对应指标留空。
    </p>
  </>;
}

function QualityTable({ rows, onOpen, period, sort, onSort, label }: {
  rows: readonly IndexRow[]; onOpen: (target: MarketInstrumentTarget) => void; period: string;
  sort: SortOrder | undefined; onSort: (metric: Metric) => void; label: string;
}) {
  if (!rows.length) return <div className="px-4 py-3"><EmptyState title="该周期暂无正斜率指数" /></div>;
  return <Table aria-label={label}>
    <TableHeader><TableRow>
      <TableHead scope="col" className="pl-4">指数</TableHead>
      {columns.map(({ key, label: title }) => {
        const direction = sort?.metric === key ? sort.direction : undefined;
        const Icon = direction === "ascending" ? ArrowUp : direction === "descending" ? ArrowDown : ArrowUpDown;
        return <TableHead key={key} scope="col" aria-sort={direction} className="px-1 text-right last:pr-4">
          <Button size="sm" variant="ghost" className="h-8 gap-1 px-1.5 text-xs" onClick={() => onSort(key)}>
            {title}<Icon aria-hidden="true" className={direction ? undefined : "opacity-50"} />
          </Button>
        </TableHead>;
      })}
    </TableRow></TableHeader>
    <TableBody>{rows.map((row) => {
      const r2 = row.trend?.regression_r2?.[period];
      const er = row.trend?.efficiency_ratio?.[period];
      const slope = row.trend?.slopes[period] ?? null;
      return <TableRow key={row.symbol} className="tabular-nums">
        <TableCell className="py-1 pl-4">
          <Button size="sm" variant="link" className="h-auto px-0 py-0 text-foreground"
            onClick={() => onOpen(row)}>{row.name}</Button>
          {row.status !== "ok" ? <span className="block text-xs text-muted-foreground">
            {row.trade_date ? `${row.trade_date} · 延迟` : row.status === "unconfigured" ? "待配置数据源" : "暂无数据"}
          </span> : null}
        </TableCell>
        <TableCell className={cn("text-right", marketTone(slope))}>
          {slope == null ? "—" : formatTrendSlope(slope)}
        </TableCell>
        <TableCell className="text-right">
          {r2 == null ? "—" : formatTrendQuality(r2)}
          {r2 == null ? null : <span className="ml-2 text-xs text-muted-foreground">{describeRegressionFit(r2)}</span>}
        </TableCell>
        <TableCell className="pr-4 text-right">{er == null ? "—" : formatTrendQuality(er)}</TableCell>
      </TableRow>;
    })}</TableBody>
  </Table>;
}
