"use client";

import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

import { formatMarketPercent, marketTone } from "./market-monitor-client";

export {
  WorkspaceBoardTable as MarketBoardTable,
  type WorkspaceBoardColumn as MarketBoardColumn,
} from "@/components/layout/workspace-board-table";

export function MarketBoardChange({ value, children }: { value?: number | null; children?: ReactNode }) {
  return <span className={cn("inline-block rounded-sm px-1.5 py-0.5 whitespace-nowrap font-medium tabular-nums", marketTone(value ?? null),
    value != null && value > 0 && "bg-market-rise/10", value != null && value < 0 && "bg-market-fall/10")}>
    {children ?? formatMarketPercent(value ?? null)}
  </span>;
}
