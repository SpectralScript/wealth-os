"use client";

import { useQueries } from "@tanstack/react-query";
import { useMemo } from "react";

import { ApiClientError } from "@/lib/api/core";

import type { ChartDateRange } from "./chart-date-range";
import { readFixedFactorHistory } from "./fixed-factor-history";
import { readMetricHistoryRange } from "./metric-history-query";
import { metricPlotSeries, metricSourceId, type HistoryMetric, type HistoryPoint, type MetricSeries } from "./metric-series";

export function useMetricSeries(items: readonly MetricSeries[], range: ChartDateRange, token?: string | null, owner?: string,
  older: readonly ChartDateRange[] = [],
) {
  const sources = useMemo(() => [...new Map(items.map(({ subject }) => [metricSourceId(subject), subject])).entries()], [items]);
  const remote = sources.flatMap(([id, subject]) => "points" in subject ? [] : [{ id, subject }]);
  const ranges = [range, ...older];
  const queries = useQueries({ queries: remote.flatMap(({ id, subject }) => ranges.map((window) => ({
    queryKey: ["metric-history-range", owner, id, window.start, window.end],
    queryFn: async ({ signal }: { signal: AbortSignal }) => {
      if ("scope" in subject) return { ...await readMetricHistoryRange(token!, subject, window, signal), unit: undefined };
      return { ...await readFixedFactorHistory(token!, subject, window, signal), events: [], statuses: [] };
    },
    enabled: Boolean(token), staleTime: "source" in subject ? 0 : 180_000,
    gcTime: "source" in subject ? 0 : 300_000, retry: false,
  }))) });
  const data = new Map(remote.map(({ id }, index) => [id, queries.slice(index * ranges.length, (index + 1) * ranges.length)]));
  const start = older.at(-1)?.start ?? range.start;
  const datasets = new Map(sources.flatMap(([id, subject]) => "points" in subject
    ? [[id, subject.points.filter((point) => point.date >= start && point.date <= range.end)
      .sort((a, b) => a.date.localeCompare(b.date) || (a.detail ?? "").localeCompare(b.detail ?? ""))] as const] : []));
  return items.map((item) => {
    const id = metricSourceId(item.subject);
    const queriesForSource = data.get(id) ?? [];
    const failed = queriesForSource.find((query) => query.isError);
    const revoked = "source" in item.subject && queriesForSource.some(({ error }) =>
      error instanceof ApiClientError && (error.isPermissionDenied || [404, 409].includes(error.status)));
    const pages = revoked ? [] : queriesForSource.flatMap((query) => query.data ? [query.data] : []);
    const records = new Map<string, HistoryPoint>();
    for (const page of pages) for (const point of page.points) {
      const key = `${point.date}:${point.detail ?? ""}`;
      if (!records.has(key)) records.set(key, point);
    }
    const points = datasets.get(id) ?? [...records.values()].sort((a, b) =>
      a.date.localeCompare(b.date) || (a.detail ?? "").localeCompare(b.detail ?? ""));
    const metric: HistoryMetric = { ...item.metric, ...pages.find((page) => page.unit)?.unit };
    const plot = metricPlotSeries({ ...item, metric }, points);
    const validPoints = points.filter((row) => Number.isFinite(row.values[item.metric.key]));
    const interruptedPages = queriesForSource.filter((query) => query.isError || query.data?.interrupted);
    const firstPending = queriesForSource.findIndex((query) => query.isPending);
    const firstIncomplete = queriesForSource.findIndex((query) => !query.data || query.data.interrupted);
    const settledWindows = firstPending < 0 ? ranges.length : firstPending;
    const loadedWindows = revoked ? 0 : firstIncomplete < 0 ? ranges.length : firstIncomplete;
    const hasEarlier = "points" in item.subject ? item.subject.points.some((point) => point.date < start)
      : Boolean(loadedWindows > 0 && queriesForSource[loadedWindows - 1]?.data?.hasEarlier);
    const refetch = interruptedPages.length ? () => Promise.all(interruptedPages.map((query) => query.refetch())) : undefined;
    return {
      item: { ...item, metric }, plot, points, validPoints, events: pages.flatMap((page) => page.events),
      settledWindows, loadedWindows, hasEarlier,
      pending: Boolean(token && queriesForSource.some((query) => query.isPending)),
      fetching: queriesForSource.some((query) => query.isFetching), error: failed?.error ?? undefined, refetch,
      interrupted: pages.some((page) => page.interrupted),
      statuses: [...new Set(pages.flatMap((page) => page.statuses))],
      requiresLogin: Boolean(queriesForSource.length && !token),
    };
  });
}
