"use client";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import type { MarketChartViewportRef } from "./wealth-market-chart-data";

export const marketBarLabels = {
  day: "日K", week: "周K", month: "月K", quarter: "季K", half_year: "半年K", year: "年K",
} as const;
export type MarketBarPeriod = keyof typeof marketBarLabels;
export type MarketMinutePeriod = "intraday" | "minute";
const periods = Object.keys(marketBarLabels) as MarketBarPeriod[];

export function createMarketViewports(source?: Record<MarketBarPeriod, MarketChartViewportRef>) {
  const entries = periods.map((period) => [period, { current: source?.[period].current ?? null }]);
  return Object.fromEntries(entries) as Record<MarketBarPeriod, MarketChartViewportRef>;
}

export function MarketChartPeriodControl({ value, onChange, closeOnly = false, compact = false, available = periods, minutes }: {
  value: MarketBarPeriod;
  onChange: (value: MarketBarPeriod) => void;
  closeOnly?: boolean;
  compact?: boolean;
  available?: readonly MarketBarPeriod[];
  minutes?: { value: MarketMinutePeriod | null; onChange: (value: MarketMinutePeriod) => void; disabled: boolean };
}) {
  const choices = [
    ...(minutes ? [{
      period: "minute", label: "分钟K", selected: minutes.value !== null, disabled: minutes.disabled,
      choose: () => minutes.onChange(minutes.value ?? "minute"),
    }] : []),
    ...available.map((period) => ({
      period, label: closeOnly ? `${marketBarLabels[period].slice(0, -1)}线` : marketBarLabels[period],
      selected: !minutes?.value && value === period, disabled: false, choose: () => onChange(period),
    })),
  ];
  return (
    <div role="group" aria-label={closeOnly ? "收盘走势周期" : "K线周期"} className="flex w-fit max-w-full flex-wrap gap-0.5 rounded-md border bg-card p-0.5">
      {choices.map(({ period, label, selected, disabled, choose }) => (
        <Button key={period} type="button" size="sm" variant={selected ? "secondary" : "ghost"}
          className={cn("h-8 px-2.5 max-sm:px-2", compact && "h-7 px-2 text-xs max-sm:px-1.5")}
          aria-pressed={selected} disabled={disabled} onClick={choose}>
          {label}
        </Button>
      ))}
    </div>
  );
}
