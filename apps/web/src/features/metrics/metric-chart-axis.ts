import type { ChartDateRange } from "./chart-date-range";
import type { MetricPlotSeries } from "./metric-series";

export type ChartWindow = { start: number; end: number };

export const chartDayTime = (day: string) => Date.parse(`${day}T00:00:00Z`);
export const chartDayLabel = (time: number) => new Date(time).toISOString().slice(0, 10);

export function observedChartRange(
  plots: readonly MetricPlotSeries[], range: ChartDateRange, mayLoadOlder: boolean,
): ChartDateRange {
  let first: string | undefined;
  for (const { points } of plots) {
    for (const [day, value] of points) {
      if (day >= range.start && day <= range.end && Number.isFinite(value) && (!first || day < first)) first = day;
    }
  }
  // 三个月的请求区间可能早于实际覆盖。只裁掉首个有效值之前的日期，保留序列中间的缺口。
  const start = first ?? (mayLoadOlder ? range.start : range.end);
  return start === range.start ? range : { start, end: range.end };
}

export function clampChartWindow(window: ChartWindow, min: number, max: number): ChartWindow {
  const width = Math.min(Math.max(0, window.end - window.start), max - min);
  const start = Math.max(min, Math.min(window.start, max - width));
  return { start, end: start + width };
}

export function chartCategoryDates(plots: readonly MetricPlotSeries[], range: ChartDateRange, tradingSessions = false): string[] {
  if (!tradingSessions && !plots.some((plot) => plot.chart === "bar")) return [];
  const dates = new Set<string>();
  // 缺值观测仍占用其日期。仅移除所有序列都没有记录的日期。
  for (const { points } of plots) {
    for (const [day] of points) if (day >= range.start && day <= range.end) dates.add(day);
  }
  return [...dates].sort();
}

export function chartCategoryPositions(times: readonly number[], window: ChartWindow): ChartWindow {
  const lowerBound = (time: number, inclusive: boolean) => {
    let low = 0;
    let high = times.length;
    while (low < high) {
      const mid = Math.floor((low + high) / 2);
      if (times[mid] < time || (inclusive && times[mid] === time)) low = mid + 1;
      else high = mid;
    }
    return low;
  };
  const start = Math.min(Math.max(0, times.length - 1), lowerBound(window.start, false));
  return { start, end: Math.max(start, lowerBound(window.end, true) - 1) };
}

export function chartCategoryTime(times: readonly number[], position: number): number {
  return times[Math.min(times.length - 1, Math.max(0, Math.round(position)))];
}
