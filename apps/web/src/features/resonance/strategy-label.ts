import names from "./strategy-names.json";

type StrategyName = (typeof names)[keyof typeof names];
const lookup = new Map<string, StrategyName>(Object.entries(names));
export const listedDividends = Object.keys(names).filter((code) => code.startsWith("DIV-"));
export const dividendSeries = names["DIV-P16-M"].formal_series_name;
export const resonanceSeries = "低位放量共振选股";

export function strategyName(code: string, fallback?: string) {
  return lookup.get(code)?.name ?? fallback;
}

export function benchmarkLabel(code: string, fallback?: string) {
  const name = strategyName(code, fallback);
  return name ? code + " · " + name : code;
}

export function strategySearchTerms(code: string) {
  const entry = lookup.get(code);
  return entry
    ? [code, entry.name, entry.legacy_name, entry.internal_code, entry.internal_series_name, entry.internal_name].join(" ")
    : code;
}
