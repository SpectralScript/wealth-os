"use client";

import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { sortTableRows, TableSortHead, useTablePager } from "@/components/ui/data-table";
import { TablePagination } from "@/components/ui/table-pagination";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { MetricHistoryButton, type HistoryMetric, type HistorySubject } from "@/features/metrics/metric-history";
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
type Metric = "name" | (typeof columns)[number]["key"];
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
      direction: previous?.metric === metric ? (previous.direction === "descending" ? "ascending" : "descending") :
        metric === "name" ? "ascending" : "descending",
    }));
  }

  function visibleRows(rows: readonly IndexRow[]) {
    const visible = risingOnly ? rows.filter((row) => (row.trend?.slopes[period] ?? 0) > 0) : rows;
    if (!sort) return visible;
    const metric = sort.metric;
    return sortTableRows(visible, row => metric === "name" ? row.name : row.trend?.[metric]?.[period], sort.direction);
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
      sort={sort} onSort={changeSort} resetKey={`${risingOnly}:${period}`} label="主要指数趋势质量" />
    {sectors.length ? <details className="min-w-0 border-t border-border pt-2">
      <summary className="mx-4 mb-2 cursor-pointer text-xs font-medium">行业与主题指数</summary>
      <QualityTable rows={visibleRows(sectors)} onOpen={onOpen} period={period}
        sort={sort} onSort={changeSort} resetKey={`${risingOnly}:${period}`} label="行业与主题指数趋势质量" />
    </details> : null}
    <p className="px-4 pb-3 pt-2 text-xs leading-relaxed text-muted-foreground">
      方向看斜率。R² 衡量对数价格的线性程度，分级仅供描述。ER 越接近 1，价格折返越少。
      窗口完全横盘或样本不足时，对应指标留空。
    </p>
  </>;
}

function QualityTable({ rows, onOpen, period, sort, onSort, label, resetKey }: {
  rows: readonly IndexRow[]; onOpen: (target: MarketInstrumentTarget) => void; period: string;
  sort: SortOrder | undefined; onSort: (metric: Metric) => void; label: string; resetKey: string;
}) {
  const [size, setSize] = useState(15);
  const pager = useTablePager(rows.length, size, `${resetKey}:${sort?.metric}:${sort?.direction}`);
  if (!rows.length) return <div className="px-4 py-3"><EmptyState title="该周期暂无正斜率指数" /></div>;
  return <><Table aria-label={label} className="min-w-[24rem]">
    <TableHeader><TableRow>
      <TableSortHead className="sticky left-0 z-[1] border-r bg-muted pl-4"
        direction={sort?.metric === "name" ? sort.direction : undefined} onSort={() => onSort("name")}>指数</TableSortHead>
      {columns.map(({ key, label: title }) => <TableSortHead key={key} className="px-1 text-right last:pr-4"
        direction={sort?.metric === key ? sort.direction : undefined} onSort={() => onSort(key)}>{title}</TableSortHead>)}
    </TableRow></TableHeader>
    <TableBody>{rows.slice(pager.start, pager.start + size).map((row) => {
      const r2 = row.trend?.regression_r2?.[period];
      const er = row.trend?.efficiency_ratio?.[period];
      const slope = row.trend?.slopes[period] ?? null;
      const subject: HistorySubject | undefined = row.kind === "index" && row.trade_date
        ? { scope: "price", kind: "index", symbol: row.symbol, name: row.name, asOf: row.trade_date } : undefined;
      const history = (key: string, title: string, unit: HistoryMetric["unit"], value: string) =>
        <MetricHistoryButton subject={subject} metric={{ key: `${key}${period}`, label: `${period} 日${title}`, unit }}>{value}</MetricHistoryButton>;
      return <TableRow key={row.symbol} className="tabular-nums">
        <TableHead scope="row" className="sticky left-0 z-[1] w-32 border-r bg-card py-2 pl-4">
          <Button size="sm" variant="link" className="h-auto whitespace-normal p-0 text-left text-foreground"
            onClick={() => onOpen(row)}>{row.name}</Button>
          {row.status !== "ok" ? <span className="block text-xs text-muted-foreground">
            {row.trade_date ? `${row.trade_date} · 延迟` : row.status === "unconfigured" ? "待配置数据源" : "暂无数据"}
          </span> : null}
        </TableHead>
        <TableCell className={cn("text-right", marketTone(slope))}>
          {history("slope", "趋势斜率", "percent", slope == null ? "—" : formatTrendSlope(slope))}
        </TableCell>
        <TableCell className="text-right">
          {history("fit", "拟合优度 R²", "number", r2 == null ? "—" : formatTrendQuality(r2))}
          {r2 == null ? null : <span className="ml-2 text-xs text-muted-foreground">{describeRegressionFit(r2)}</span>}
        </TableCell>
        <TableCell className="pr-4 text-right">{history("efficiency", "效率比 ER", "number", er == null ? "—" : formatTrendQuality(er))}</TableCell>
      </TableRow>;
    })}</TableBody>
  </Table>
    {rows.length > 15 ? <TablePagination label={label} page={pager.index} pageCount={pager.pages} pageSize={size}
      total={rows.length} onPageChange={pager.setPage} onPageSizeChange={next => { setSize(next); pager.setPage(0); }} /> : null}
  </>;
}
