"use client";

import { ArrowDown, ArrowUp, ArrowUpDown, ChartCandlestick } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";

import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import { formatMarketNumber, formatMarketPercent, marketChange, marketTone, type MarketBenchmark } from "./market-monitor-client";

const groups = { all: "全部指数", market: "大盘基准", size: "规模与宽基", style: "板块与风格" } as const;
const statuses = { delayed: "延迟", empty: "暂无行情", unavailable: "暂不可用", unconfigured: "待配置", ok: "" } as const;
const comparable = {
  close: (item: MarketBenchmark) => item.close,
  difference: (item: MarketBenchmark) => item.close !== null && item.previous_close !== null ? item.close - item.previous_close : null,
  change: (item: MarketBenchmark) => marketChange(item.close, item.previous_close),
};
type SortKey = keyof typeof comparable;
const sortColumns: { key: SortKey; label: string }[] = [
  { key: "close", label: "收盘" }, { key: "difference", label: "涨跌点数" }, { key: "change", label: "涨跌幅" },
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

export function MarketBenchmarkBoard({ items, pending, error, retry }: {
  items: MarketBenchmark[]; pending: boolean; error: boolean; retry: () => void;
}) {
  const details = useInstrumentMarketDialog();
  const [filter, setFilter] = useState("");
  const [group, setGroup] = useState<keyof typeof groups>("all");
  const [sort, setSort] = useState<{ key: SortKey; ascending: boolean }>();
  const keyword = filter.trim().toUpperCase();
  const visible = items.filter((item) =>
    (group === "all" || item.group === group) &&
    (!keyword || [item.name, item.symbol, item.focus].some((text) => text.toUpperCase().includes(keyword))),
  );
  if (sort) {
    const value = comparable[sort.key];
    visible.sort((a, b) => {
      const left = value(a);
      const right = value(b);
      if (left === null) return right === null ? 0 : 1;
      if (right === null) return -1;
      return sort.ascending ? left - right : right - left;
    });
  }

  return <Card className="min-w-0 overflow-hidden shadow-none">
    <div className="flex flex-wrap items-center justify-between gap-3 border-b px-4 py-3">
      <h2 id="market-benchmark-title" className="scroll-mt-24 text-base font-semibold">主要指数</h2>
      <div className="flex min-w-0 flex-wrap items-center gap-2">
        <Input type="search" value={filter} onChange={(event) => setFilter(event.target.value)}
          aria-label="筛选指数" placeholder="名称或代码" className="h-8 w-40 sm:w-48" />
        <Select value={group} onValueChange={(value) => setGroup(value as keyof typeof groups)}>
          <SelectTrigger aria-label="指数分类" className="h-8 w-auto"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{Object.entries(groups).map(([value, label]) =>
            <SelectItem key={value} value={value}>{label}</SelectItem>)}</SelectGroup></SelectContent>
        </Select>
      </div>
    </div>
    {error ? <div role="status" className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-2 text-sm text-muted-foreground">
      {items.length ? "行情更新失败，显示上次读取结果。" : "暂时无法读取指数行情。"}
      <Button variant="outline" size="sm" onClick={retry}>重试</Button>
    </div> : null}
    {pending ? <LoadingState>正在读取指数行情…</LoadingState> : visible.length ? (
      <Table aria-label="主要指数行情" className="min-w-[42rem]">
        <TableHeader>
          <TableRow className="bg-muted/45">
            <TableHead className="px-4">指数</TableHead>
            {sortColumns.map(({ key, label }) => {
              const active = sort?.key === key;
              const Icon = active ? (sort.ascending ? ArrowUp : ArrowDown) : ArrowUpDown;
              return <TableHead key={key} className="text-right"
                aria-sort={active ? (sort.ascending ? "ascending" : "descending") : undefined}>
                <Button variant="ghost" size="sm" className="-mr-2 h-8 px-2 text-xs"
                  onClick={() => setSort({ key, ascending: active && !sort.ascending })}>
                  {label}<Icon aria-hidden="true" className="size-3.5" />
                </Button>
              </TableHead>;
            })}
            <TableHead className="text-right">近 14 日</TableHead>
            <TableHead className="px-4 text-right">收盘日期 / 来源</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {visible.map((item) => {
            const ratio = comparable.change(item);
            return <TableRow key={item.symbol}>
              <TableCell className="p-0">
                <Button variant="ghost" className="group h-auto w-full justify-start rounded-none px-4 py-2 text-left"
                  onClick={() => details?.open({ kind: "index", symbol: item.symbol, name: item.name })}>
                  <span className="grid gap-0.5">
                    <span className="flex items-baseline gap-2">
                      <span className="font-semibold">{item.name}</span>
                      <span className="text-xs font-normal text-muted-foreground">{item.symbol}</span>
                    </span>
                    <span className="text-xs font-normal text-muted-foreground">{item.focus}</span>
                  </span>
                  <ChartCandlestick aria-hidden="true" className="ml-auto text-muted-foreground group-hover:text-foreground" />
                </Button>
              </TableCell>
              <TableCell className="text-right font-medium tabular-nums">{formatMarketNumber(item.close)}</TableCell>
              <TableCell className={cn("text-right tabular-nums", marketTone(ratio))}>{formatMarketNumber(comparable.difference(item), true)}</TableCell>
              <TableCell className={cn("text-right font-semibold tabular-nums", marketTone(ratio))}>{formatMarketPercent(ratio)}</TableCell>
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
      action={items.length ? <Button variant="outline" size="sm" onClick={() => { setFilter(""); setGroup("all"); }}>清除筛选</Button> : undefined} /> : null}
  </Card>;
}
