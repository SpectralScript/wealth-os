"use client";

import { useCallback, useEffect, useState } from "react";

import { shiftIsoDateMonths } from "@/lib/time";

import type { ChartDateRange } from "./chart-date-range";
import { shiftHistoryDate } from "./metric-history-query";

export const firstIndicatorDate = "1990-01-01";

export function initialIndicatorRange(end: string, floor = firstIndicatorDate): ChartDateRange {
  const start = shiftIsoDateMonths(end, -3);
  return { start: start < floor ? floor : start, end };
}

export function olderIndicatorRange(start: string, floor = firstIndicatorDate): ChartDateRange | null {
  return start > floor ? initialIndicatorRange(shiftHistoryDate(start, -1), floor) : null;
}

export function loadedIndicatorRange(latest: ChartDateRange, older: readonly ChartDateRange[],
  sources: readonly { settledWindows: number; loadedWindows: number }[],
): ChartDateRange {
  // 等同一窗口的读取结束后再扩展时间轴。部分来源失败时仍可浏览其他来源。
  const settled = Math.min(older.length + 1, ...sources.map((source) => source.settledWindows));
  const loaded = Math.max(1, ...sources.map((source) => source.loadedWindows));
  return { start: older[Math.min(settled, loaded) - 2]?.start ?? latest.start, end: latest.end };
}

export function useIndicatorTimeline(end: string, floor = firstIndicatorDate) {
  const latest = initialIndicatorRange(end, floor);
  const [loaded, setLoaded] = useState<{ end: string; older: ChartDateRange[] }>();
  const older = loaded?.end === end ? loaded.older : [];
  const start = older.at(-1)?.start ?? latest.start;
  const loadOlder = useCallback(() => {
    setLoaded((previous) => {
      const pages = previous?.end === end ? previous.older : [];
      const next = olderIndicatorRange(start, floor);
      if (!next || (pages.at(-1)?.start ?? latest.start) !== start) return previous;
      return { end, older: [...pages, next] };
    });
  }, [end, floor, start, latest.start]);
  return { latest, older, hasMore: start > floor, loadOlder };
}

export type IndicatorHistoryControls = {
  pending: boolean;
  failed?: boolean;
  hasMore: boolean;
  shouldPrefetch?: boolean;
  loadOlder: () => void;
  retry?: () => void;
};

export function useIndicatorPrefetch(history?: IndicatorHistoryControls) {
  const canPrefetch = history?.shouldPrefetch && history.hasMore && !history.pending;
  const load = history?.loadOlder;
  useEffect(() => {
    if (!canPrefetch || !load) return;
    const timer = window.setTimeout(load, 500);
    return () => window.clearTimeout(timer);
  }, [canPrefetch, load]);
}
