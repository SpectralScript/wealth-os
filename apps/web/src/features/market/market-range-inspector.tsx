"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import { useState } from "react";
import { ArrowUpRight } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { CloseDrawdown } from "./close-drawdown";
import { chartPeriods, windowStats } from "@/features/metrics/chart-window";
import type { MarketChartDates, WealthMarketChartRow } from "./wealth-market-chart-data";
import { formatMarketPercent, marketChange, marketTone } from "./market-monitor-client";

export function MarketRangeInspector({ points, dates, format, onRange, onSelect, candles }: {
  points: readonly WealthMarketChartRow[];
  dates: MarketChartDates;
  format: (value: number) => string;
  onRange: (start: string) => void;
  onSelect: (date: string) => void;
  candles: boolean;
}) {
  const [open, setOpen] = useState(false);
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button type="button" variant="outline" size="sm" className="h-7 px-2 text-xs">区间分析</Button>
      </PopoverTrigger>
      {open && (
        <PopoverContent align="end" aria-label="行情区间分析" collisionPadding={12}
          className="grid max-h-[min(75dvh,var(--radix-popover-content-available-height))] w-[min(23rem,90vw)] gap-3 overflow-y-auto">
          <div role="group" aria-label="已加载行情的显示区间" className="flex flex-wrap gap-1">
            {chartPeriods({ start: points[0].trade_date, end: points[points.length - 1].trade_date }).map((item) => (
              <Button key={item.label} type="button" size="sm" variant="secondary" className="px-2 text-xs"
                onClick={() => onRange(item.start)}>{item.label}</Button>
            ))}
          </div>
          <RangeReadout points={points} dates={dates} candles={candles} format={format}
            onSelect={(day) => { onSelect(day); setOpen(false); }} />
        </PopoverContent>
      )}
    </Popover>
  );
}

function RangeReadout({ points, dates, format, onSelect, candles }: Omit<Parameters<typeof MarketRangeInspector>[0], "onRange">) {
  const visible = points.filter((point) => point.trade_date >= dates.start && point.trade_date <= dates.end);
  const stats = (field: "high" | "low" | "close") =>
    windowStats(visible.map((row) => [row.trade_date, row[field] ?? null]), dates);
  const { first, last, high, low, count } = stats("close");
  const change = count > 1 && first && last && first[1] > 0 ? marketChange(last[1], first[1]) : null;
  const details = [
    ["首个收盘", first], ["末个收盘", last],
    [candles ? "最高价" : "最高收盘", candles ? stats("high").high : high],
    [candles ? "最低价" : "最低收盘", candles ? stats("low").low : low],
  ] as const;
  return (
    <ContentLayout layout="grid" spacing="tight">
      <p className="text-xs tabular-nums text-muted-foreground">{dates.start} 至 {dates.end} · {count} 个有效收盘</p>
      <div className="flex items-baseline justify-between border-b pb-2 text-sm">
        首末收盘涨跌幅
        <strong className={marketTone(change)}>{formatMarketPercent(change)}</strong>
      </div>
      <CloseDrawdown rows={visible} onSelect={onSelect} />
      {details.map(([label, point]) => (
        <Button type="button" key={label} variant="ghost" size="sm" disabled={!point}
          className="justify-between px-1 tabular-nums" onClick={() => point && onSelect(point[0])}>
          <span>{label}</span><strong>{point ? format(point[1]) : "—"}</strong>
          <span className="ml-auto text-xs text-muted-foreground">{point?.[0]}</span>
          <ArrowUpRight aria-hidden />
        </Button>
      ))}
      <p className="text-xs text-muted-foreground">按当前图表价格口径计算。选择一行可定位到对应日期。</p>
    </ContentLayout>
  );
}
