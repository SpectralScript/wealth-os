"use client";

import { loadedIndicatorRange, useIndicatorTimeline, type IndicatorHistoryControls } from "./indicator-timeline";
import type { MetricSeries } from "./metric-series";
import { useMetricSeries } from "./use-metric-series";

export function useIndicatorSeriesTimeline(items: readonly MetricSeries[], end: string, token?: string | null,
  owner?: string, floor?: string,
) {
  const timeline = useIndicatorTimeline(end, floor);
  const results = useMetricSeries(items, timeline.latest, token, owner, timeline.older);
  const failed = results.some((result) => result.error || result.interrupted);
  const extent = loadedIndicatorRange(timeline.latest, timeline.older, results.filter((result) => !result.requiresLogin));
  const history: IndicatorHistoryControls = {
    pending: results.some((result) => result.pending || result.fetching),
    failed,
    hasMore: timeline.hasMore && results.some((result) =>
      !result.requiresLogin && !result.error && !result.interrupted && result.hasEarlier),
    shouldPrefetch: !timeline.older.length,
    loadOlder: timeline.loadOlder,
    retry: failed ? () => results.forEach((result) => { void result.refetch?.(); }) : undefined,
  };
  return { latest: timeline.latest, extent, results, history };
}
