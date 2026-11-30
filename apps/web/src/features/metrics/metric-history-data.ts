import type { OpenApiSchemas } from "@/types/openapi.generated";

export function metricPoints<Row>(rows: readonly Row[], date: (row: Row) => string,
  values: (row: Row) => Readonly<Record<string, number | null | undefined>>, detail?: (row: Row) => string | null | undefined,
): OpenApiSchemas["StrategyHistoryPoint"][] {
  return rows.map((row) => ({
    date: date(row), detail: detail?.(row),
    values: Object.fromEntries(Object.entries(values(row)).map(([key, value]) => [key, value != null && Number.isFinite(value) ? value : null])),
  }));
}

type TrendQuote = Pick<OpenApiSchemas["MarketMonitorBar"], "trade_date" | "trend">;

export function trendMetricPoints(rows: readonly TrendQuote[]) {
  return metricPoints(rows, (row) => row.trade_date, ({ trend }) => ({
    ...Object.fromEntries(Object.entries(trend?.moving_averages ?? {}).map(([period, value]) => [`ma${period}`, value])),
    ...Object.fromEntries(Object.entries(trend?.slopes ?? {}).map(([period, value]) => [`slope${period}`, value])),
    ...Object.fromEntries(Object.entries(trend?.regression_r2 ?? {}).map(([period, value]) => [`fit${period}`, value])),
    ...Object.fromEntries(Object.entries(trend?.efficiency_ratio ?? {}).map(([period, value]) => [`efficiency${period}`, value])),
    acceleration: trend?.acceleration,
  }));
}

export function reportNumber(value: string | number | null | undefined) {
  if (value == null || value === "") return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}
