"use client";

import type { ReactNode } from "react";

import { WorkspaceBoardDelta } from "@/components/layout/workspace-board-table";

import { formatMarketPercent } from "./market-monitor-client";

export {
  WorkspaceBoardTable as MarketBoardTable,
  type WorkspaceBoardColumn as MarketBoardColumn,
} from "@/components/layout/workspace-board-table";

export function MarketBoardChange({ value, children }: { value?: number | null; children?: ReactNode }) {
  return <WorkspaceBoardDelta value={value}>
    {children ?? formatMarketPercent(value ?? null)}
  </WorkspaceBoardDelta>;
}
