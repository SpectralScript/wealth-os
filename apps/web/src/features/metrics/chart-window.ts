import { shiftIsoDateMonths } from "@/lib/time";
import type { ChartDateRange } from "./chart-date-range";

export function chartPeriods({ start, end }: ChartDateRange) {
  const presets = [
    { label: "近1月", start: shiftIsoDateMonths(end, -1) },
    { label: "近3月", start: shiftIsoDateMonths(end, -3) },
    { label: "近6月", start: shiftIsoDateMonths(end, -6) },
    { label: "今年", start: end.slice(0, 4) + "-01-01" },
    { label: "近1年", start: shiftIsoDateMonths(end, -12) },
  ];
  return [...presets.filter((item) => item.start > start && item.start < end), { label: "全部", start }];
}

type Observation = [string, number];

export function windowStats(points: readonly [string, number | null][], range: ChartDateRange) {
  let first: Observation | undefined;
  let last: Observation | undefined;
  let high: Observation | undefined;
  let low: Observation | undefined;
  let count = 0;
  for (const [day, value] of points) {
    if (day < range.start || day > range.end || value == null || !Number.isFinite(value)) continue;
    count++;
    if (!first || day < first[0]) first = [day, value];
    if (!last || day >= last[0]) last = [day, value];
    if (!high || value > high[1]) high = [day, value];
    if (!low || value < low[1]) low = [day, value];
  }
  return { first, last, high, low, count };
}
