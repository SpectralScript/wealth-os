"use client";

import { Button } from "@/components/ui/button";

import type { MarketChartViewportRef } from "./wealth-market-chart-data";

export const marketBarLabels = {
  day: "日K", week: "周K", month: "月K", quarter: "季K", half_year: "半年K", year: "年K",
} as const;
export type MarketBarPeriod = keyof typeof marketBarLabels;
const periods = Object.keys(marketBarLabels) as MarketBarPeriod[];

export function createMarketViewports(source?: Record<MarketBarPeriod, MarketChartViewportRef>) {
  const entries = periods.map((period) => [period, { current: source?.[period].current ?? null }]);
  return Object.fromEntries(entries) as Record<MarketBarPeriod, MarketChartViewportRef>;
}

export function MarketChartPeriodControl({ value, onChange }: {
  value: MarketBarPeriod;
  onChange: (value: MarketBarPeriod) => void;
}) {
  return (
    <div role="group" aria-label="K线周期" className="flex w-fit max-w-full flex-wrap gap-0.5 rounded-md border bg-card p-0.5">
      {periods.map((period) => (
        <Button key={period} type="button" size="sm" variant={value === period ? "secondary" : "ghost"}
          className="h-8 px-2.5 max-sm:px-2" aria-pressed={value === period} onClick={() => onChange(period)}>
          {marketBarLabels[period]}
        </Button>
      ))}
    </div>
  );
}
