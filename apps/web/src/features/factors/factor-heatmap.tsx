"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { factorHeatColor } from "./factor-presentation";

const signed = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2, signDisplay: "exceptZero" });
const offsets: Record<string, readonly [number, number]> = {
  ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1],
};

export function FactorHeatmapLegend({ extent = 1, ratio, unsigned }: {
  extent?: number; ratio?: boolean; unsigned?: boolean;
}) {
  const format = (value: number) => ratio
    ? value.toLocaleString("zh-CN", { style: "percent", maximumFractionDigits: 3 }) : signed.format(value);
  const low = unsigned ? 0 : -extent;
  return <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-muted-foreground">
    <div className="grid min-w-44 gap-1" role="img"
      aria-label={`色标从 ${format(low)} 到 ${format(extent)}，${unsigned ? "蓝色越深数值越高" : "暖色表示负值，蓝色表示正值"}`}>
      <div className="flex h-2 overflow-hidden rounded-sm" aria-hidden="true">
        {[-1, -0.75, -0.5, -0.25, 0, 0.25, 0.5, 0.75, 1].filter((step) => !unsigned || step >= 0).map((step) => <span key={step} className="flex-1 bg-muted/40"
          style={{ backgroundColor: factorHeatColor(step * extent, extent) }} />)}
      </div>
      <div className="flex justify-between gap-2 tabular-nums" aria-hidden="true">
        <span>{format(low)}</span>{!unsigned && <span>0</span>}<span>{format(extent)}</span>
      </div>
    </div>
    <span className="inline-flex items-center gap-1.5"><span aria-hidden="true" className="rounded-sm bg-muted px-1.5">—</span>值不可用</span>
    <span>方向键移动，回车查看</span>
  </div>;
}

export function useFactorHeatmapNavigation(activeRow: number, activeColumn: number, rows: number, columns: number) {
  const [cursor, setCursor] = useState<readonly [number, number]>();
  const [focusRow, focusColumn] = cursor && cursor[0] < rows && cursor[1] < columns ? cursor : [activeRow, activeColumn];
  return (row: number, column: number) => ({
    tabIndex: row === focusRow && column === focusColumn ? 0 : -1,
    onFocus: () => setCursor([row, column]),
  });
}

export function FactorHeatmapCell({ row, column, value, extent, text, label, selected, onSelect, navigation }: {
  row: number; column: number; value?: number | null; extent?: number; text: string; label: string;
  selected: boolean; onSelect: () => void; navigation: ReturnType<typeof useFactorHeatmapNavigation>;
}) {
  return <Button type="button" variant="ghost" size="sm" data-factor-heatmap-cell={`${row}:${column}`}
    aria-label={label} aria-pressed={selected} onClick={onSelect} {...navigation(row, column)}
    onKeyDown={(event) => {
      const offset = offsets[event.key];
      if (!offset || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      event.preventDefault();
      event.currentTarget.closest("table")?.querySelector<HTMLButtonElement>(
        `[data-factor-heatmap-cell="${row + offset[0]}:${column + offset[1]}"]`,
      )?.focus();
    }}
    className={cn("h-11 w-full min-w-20 border border-transparent text-sm tabular-nums aria-pressed:border-primary aria-pressed:font-semibold focus-visible:relative focus-visible:z-10",
      value == null ? "bg-muted text-muted-foreground" : "bg-card")}
    style={{ backgroundColor: factorHeatColor(value, extent) }}>{text}</Button>;
}
