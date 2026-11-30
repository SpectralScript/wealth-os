import type { MetricHistoryPoint } from "@/features/metrics/metric-history-query";

export const strategyComparisonLimit = 4;

export function compareHistory(points: readonly MetricHistoryPoint[], dates: readonly string[] | undefined, key: string, splitByIndustry: boolean) {
  const byDate = new Map(points.map((point) => [point.date, point]));
  const valid = points.filter((point) => point.values[key] != null);
  let lastIndustry: string | null | undefined;
  return {
    count: valid.length,
    latest: valid.at(-1),
    line: dates?.flatMap((date): [string, number | null][] => {
      const point = byDate.get(date);
      const value = point?.values[key] ?? null;
      const boundary = splitByIndustry && lastIndustry !== undefined && point && point.detail !== lastIndustry;
      if (splitByIndustry && point) lastIndustry = point.detail;
      return boundary && value != null ? [[date, null], [date, value]] : [[date, value]];
    }) ?? valid.map((point): [string, number | null] => [point.date, point.values[key] ?? null]),
  };
}
