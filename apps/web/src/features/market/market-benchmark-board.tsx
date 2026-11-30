"use client";

import { ChartCandlestick, Search } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { sortTableRows, TableSortHead } from "@/components/ui/data-table";
import { Table, TableBody, TableCell, TableHeader, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";

import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import { formatMarketNumber, formatMarketPercent, isMarketIndexSymbol, marketChange, marketTone, type MarketBenchmark } from "./market-monitor-client";
import { MarketMovementTiles, MarketScanViewSwitch, type MarketScanView } from "./market-scan-view";

const groups = { all: "全部指数", market: "大盘基准", size: "规模与宽基", style: "板块与风格" } as const;
const statuses = { delayed: "延迟", empty: "暂无行情", unavailable: "暂不可用", unconfigured: "待配置", ok: "" } as const;
const comparable = {
  name: (item: MarketBenchmark) => item.name,
  date: (item: MarketBenchmark) => item.trade_date,
  trend: (item: MarketBenchmark) => {
    const first = item.recent_closes[0];
    const last = item.recent_closes.at(-1);
    return item.recent_closes.length >= 2 && first > 0 && last != null ? last / first - 1 : null;
  },
  close: (item: MarketBenchmark) => item.close,
  difference: (item: MarketBenchmark) => item.close !== null && item.previous_close !== null ? item.close - item.previous_close : null,
  change: (item: MarketBenchmark) => marketChange(item.close, item.previous_close),
};
type SortKey = keyof typeof comparable;
const sortColumns: { key: SortKey; label: string }[] = [
  { key: "close", label: "收盘" }, { key: "change", label: "涨跌幅" }, { key: "difference", label: "涨跌点数" },
];

export function SeriesTrend({ values, className, wide = false }: { values: number[]; className?: string; wide?: boolean }) {
  if (values.length < 2) return null;
  const min = Math.min(...values);
  const span = Math.max(...values) - min;
  const coordinates = values.map((value, i) =>
    `${i * 92 / (values.length - 1) + 2},${span === 0 ? 16 : 28 - (value - min) * 24 / span}`).join(" ");
  return <svg aria-hidden="true" viewBox="0 0 96 32" preserveAspectRatio={wide ? "none" : undefined}
    className={cn("h-7 w-20 max-w-full", className)}>
    <polyline points={coordinates} stroke="currentColor" strokeWidth="1.5" vectorEffect="non-scaling-stroke" strokeLinejoin="round" fill="none" />
  </svg>;
}

export function MarketBenchmarkBoard({ items, pending, error, retry, allowLookup = false, initialSymbol = "" }: {
  items: MarketBenchmark[]; pending: boolean; error: boolean; retry: () => void;
  allowLookup?: boolean; initialSymbol?: string;
}) {
  const details = useInstrumentMarketDialog();
  const searchId = useId();
  const [filter, setFilter] = useState(initialSymbol);
  const [group, setGroup] = useState<keyof typeof groups>("all");
  const [sort, setSort] = useState<{ key: SortKey; ascending: boolean }>();
  const [display, setDisplay] = useState<MarketScanView>("table");
  const keyword = filter.trim().toUpperCase();
  const canLookUp = allowLookup && isMarketIndexSymbol(keyword);
  const matching = items.filter((item) =>
    (group === "all" || item.group === group) &&
    (!keyword || [item.name, item.symbol, item.focus].some((text) => text.toUpperCase().includes(keyword))),
  );
  const visible = sort ? sortTableRows(matching, comparable[sort.key], sort.ascending ? "ascending" : "descending") : matching;
  const heading = (key: SortKey, label: string, className?: string) => <TableSortHead key={key} className={className}
    direction={sort?.key === key ? sort.ascending ? "ascending" : "descending" : undefined}
    onSort={() => setSort({ key, ascending: sort?.key === key ? !sort.ascending : key === "name" })}>
    {label}
  </TableSortHead>;
  function openIndex(symbol: string, name: string) {
    details?.open({ kind: "index", symbol, name });
  }

  return <Card variant="flat" className="min-w-0 overflow-hidden">
    <div className="flex flex-wrap items-center justify-between gap-x-5 gap-y-3 border-b px-4 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 id="market-benchmark-title" className="scroll-mt-24 text-base font-semibold">主要指数</h2>
        {items.length ? <span role="status" className="text-xs tabular-nums text-muted-foreground">{visible.length} / {items.length} 只</span> : null}
        {items.length ? <MarketScanViewSwitch value={display} onChange={setDisplay} /> : null}
      </div>
      <form className="min-w-0 max-sm:w-full" onSubmit={(event) => {
        event.preventDefault();
        if (canLookUp) openIndex(keyword, items.find((item) => item.symbol === keyword)?.name ?? keyword);
      }}>
        <FieldGroup className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-2 sm:flex sm:flex-row">
          <Field className="min-w-0 sm:w-48">
            <FieldLabel className="sr-only" htmlFor={searchId}>筛选指数</FieldLabel>
            <Input id={searchId} type="search" value={filter} onChange={(event) => setFilter(event.target.value)}
              placeholder="筛选名称或代码" className="h-9" />
          </Field>
          <Select value={group} onValueChange={(value) => setGroup(value as keyof typeof groups)}>
            <SelectTrigger aria-label="指数分类" className="h-9 w-auto"><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>{Object.entries(groups).map(([value, label]) =>
              <SelectItem key={value} value={value}>{label}</SelectItem>)}</SelectGroup></SelectContent>
          </Select>
          {canLookUp ? <Button type="submit" variant="outline" size="sm" className="col-span-2 w-fit">
            <Search aria-hidden="true" />按代码查看</Button> : null}
        </FieldGroup>
      </form>
    </div>
    {error ? <div role="status" className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-2 text-sm text-muted-foreground">
      {items.length ? "行情更新失败，显示上次读取结果。" : "暂时无法读取指数行情。"}
      <Button variant="outline" size="sm" onClick={retry}>重试</Button>
    </div> : null}
    {pending ? <LoadingState>正在读取指数行情…</LoadingState> : visible.length && display === "tiles" ? (
      <MarketMovementTiles metric="收盘涨跌幅" items={visible.map((item) => {
        const ratio = comparable.change(item);
        return {
          id: item.symbol,
          name: item.name,
          value: ratio,
          display: formatMarketPercent(ratio),
          secondary: formatMarketNumber(item.close),
          note: [item.symbol, item.trade_date, statuses[item.status]].filter(Boolean).join(" · "),
          preview: <SeriesTrend values={item.recent_closes} className={marketTone(ratio)} />,
          open: () => openIndex(item.symbol, item.name),
        };
      })} />
    ) : visible.length ? (
      <Table aria-label="主要指数行情" className="min-w-[39rem]">
        <TableHeader>
          <TableRow className="bg-muted/45">
            {heading("name", "指数", "sticky left-0 z-[1] min-w-32 border-r bg-muted px-3 sm:min-w-48 sm:px-4")}
            {sortColumns.map(({ key, label }) => heading(key, label, "whitespace-nowrap text-right"))}
            {heading("trend", "近 14 日", "text-right")}
            {heading("date", "收盘日期 / 来源", "px-4 text-right")}
          </TableRow>
        </TableHeader>
        <TableBody>
          {visible.map((item) => {
            const ratio = comparable.change(item);
            return <TableRow key={item.symbol}>
              <TableCell className="sticky left-0 z-[1] w-36 border-r bg-card p-0 sm:w-56">
                <Button variant="ghost" className="group h-auto w-full min-w-0 justify-start rounded-none whitespace-normal px-3 py-2.5 text-left sm:px-4"
                  onClick={() => openIndex(item.symbol, item.name)}>
                  <span className="grid min-w-0 gap-0.5">
                    <span className="flex flex-wrap items-baseline gap-x-2">
                      <span className="font-semibold">{item.name}</span>
                      <span className="text-xs font-normal text-muted-foreground">{item.symbol}</span>
                    </span>
                    <span className="text-xs font-normal text-muted-foreground">{item.focus}</span>
                  </span>
                  <ChartCandlestick aria-hidden="true" className="ml-auto hidden text-muted-foreground group-hover:text-foreground sm:block" />
                </Button>
              </TableCell>
              <TableCell className="text-right font-medium tabular-nums">{formatMarketNumber(item.close)}</TableCell>
              <TableCell className={cn("text-right font-semibold tabular-nums", marketTone(ratio))}>{formatMarketPercent(ratio)}</TableCell>
              <TableCell className={cn("text-right tabular-nums", marketTone(ratio))}>{formatMarketNumber(comparable.difference(item), true)}</TableCell>
              <TableCell className="py-0"><SeriesTrend values={item.recent_closes} className={cn("ml-auto w-16", marketTone(ratio))} /></TableCell>
              <TableCell className="px-4 text-right text-xs text-muted-foreground tabular-nums">
                {item.trade_date ?? "—"}
                <span className="block">{item.source}{statuses[item.status] ? ` · ${statuses[item.status]}` : ""}</span>
              </TableCell>
            </TableRow>;
          })}
        </TableBody>
      </Table>
    ) : !error ? <EmptyState title={items.length ? "没有匹配的指数" : "暂无指数行情"}
      action={items.length ? <Button type="button" variant="outline" size="sm"
        onClick={() => { setFilter(""); setGroup("all"); }}>清除筛选</Button> : undefined}>
      {canLookUp ? "可按完整代码打开指数详情。" : undefined}
    </EmptyState> : null}
  </Card>;
}
