import { getJson } from "@/lib/api/core";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { readMarketHistoryPage } from "@/features/market/market-monitor-client";
import { todayChinaIsoDate } from "@/lib/time";

import type { ChartDateRange } from "./chart-date-range";
import { trendMetricPoints } from "./metric-history-data";
import type { HistorySubject } from "./metric-series";

export type MetricHistoryPage = OpenApiSchemas["StrategyHistoryRead"];
export type MetricHistoryPoint = OpenApiSchemas["StrategyHistoryPoint"];

export function shiftHistoryDate(date: string, days: number) {
  const day = new Date(`${date}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() + days);
  return day.toISOString().slice(0, 10);
}

export function readMetricHistoryPage(token: string, subject: HistorySubject, before: string | null, signal: AbortSignal) {
  const params = new URLSearchParams();
  if (before) params.set("before", before);
  if (subject.kind) params.set("kind", subject.kind);
  if (subject.instrumentId) params.set("instrument_id", subject.instrumentId);
  if (subject.scope === "price" && subject.adjustment && subject.adjustment !== "raw") {
    params.set("adjustment", subject.adjustment);
    if (subject.adjustmentAnchor) params.set("adjustment_anchor", subject.adjustmentAnchor);
  }
  return getJson<MetricHistoryPage>(
    `/api/v1/market-monitor/strategy-history/${subject.scope}/${encodeURIComponent(subject.symbol)}?${params}`, token, signal,
  );
}

export async function readMetricHistoryRange(
  token: string, subject: HistorySubject, range: ChartDateRange, signal: AbortSignal,
) {
  const end = subject.asOf && subject.asOf < range.end ? subject.asOf : range.end;
  let cursor = shiftHistoryDate(end, 1);
  const points = new Map<string, MetricHistoryPoint>();
  const statuses = new Set<MetricHistoryPage["status"]>();
  const events = new Map<string, NonNullable<MetricHistoryPage["events"]>[number]>();
  let interrupted = false;
  let hasEarlier = end < range.start;
  while (end >= range.start) {
    const page = await loadMetricPage(token, subject, cursor, signal).catch((error: unknown) => {
      if (signal.aborted || (!points.size && !events.size)) throw error;
      return null;
    });
    if (!page) {
      interrupted = true;
      break;
    }
    statuses.add(page.status);
    if (page.status === "unavailable") interrupted = true;
    page.points?.forEach((point) => {
      if (point.date < range.start || point.date > end) return;
      const key = `${point.date}:${point.detail ?? ""}`;
      if (!points.has(key)) points.set(key, point);
    });
    page.events?.forEach((event) => {
      const day = todayChinaIsoDate(new Date(event.published_at));
      if (day >= range.start && day <= end && !events.has(event.id)) events.set(event.id, event);
    });
    const next = page.next_before;
    hasEarlier = Boolean(next && next < cursor)
      || Boolean(page.points?.some((point) => point.date < range.start))
      || Boolean(page.events?.some((event) => todayChinaIsoDate(new Date(event.published_at)) < range.start));
    if (!next || next >= cursor || next <= range.start) break;
    cursor = next;
  }
  return {
    points: [...points.values()].sort((a, b) => a.date.localeCompare(b.date) || (a.detail ?? "").localeCompare(b.detail ?? "")),
    events: [...events.values()].sort((a, b) => b.published_at.localeCompare(a.published_at)),
    statuses: [...statuses], interrupted, hasEarlier,
  };
}

async function loadMetricPage(token: string, subject: HistorySubject, before: string, signal: AbortSignal) {
  if (subject.scope !== "price" || !subject.kind || !subject.trend) return readMetricHistoryPage(token, subject, before, signal);
  const page = await readMarketHistoryPage(token, subject.kind, subject.symbol, before, signal, subject.trend, "day", {
    adjustment: subject.adjustment, anchor: subject.adjustmentAnchor,
  });
  return {
    scope: "price",
    status: page.adjustment_status === "permission" ? "permission" :
      page.status === "delayed" || page.adjustment_status === "partial" ? "partial" : page.status,
    start: page.next_before ?? page.rows[0]?.trade_date ?? before,
    end: page.rows.at(-1)?.trade_date ?? before,
    next_before: page.next_before,
    points: trendMetricPoints(page.rows),
  } satisfies MetricHistoryPage;
}
