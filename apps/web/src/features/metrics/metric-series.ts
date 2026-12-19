import type { OpenApiSchemas } from "@/types/openapi.generated";

export type HistoryPoint = OpenApiSchemas["StrategyHistoryPoint"] & { availableOn?: string };
export type HistoryScope = OpenApiSchemas["StrategyHistoryRead"]["scope"];
export type HistoryUnit = "number" | "percent" | "points" | "amount" | "money" | "eps" | "rank" | "count" | "price" | "index" | "volume";
export type HistoryMetric = { key: string; label: string; unit: HistoryUnit; unitLabel?: string; description?: string;
  bounds?: [number, number]; chart?: "line" | "bar" | "step" | "area" | "points" };
export type HistorySubject = { scope: HistoryScope; symbol: string; name: string; kind?: "stock" | "fund" | "index"; instrumentId?: string; asOf?: string; trend?: Record<string, string>;
  adjustment?: "raw" | "forward_adjusted" | "backward_adjusted"; adjustmentAnchor?: string | null };
export type HistoryDataset = { id?: string; name: string; description: string; points: readonly HistoryPoint[]; frequency?: "日线" | "月度" | "报告期" | "研究窗口"; metrics?: readonly HistoryMetric[] };
export type FixedFactorHistory = {
  source: "fixed-factor"; name: string; symbol: string; configurationId: string; datasetId: string;
  factor: string; definitionHash?: string; paged: boolean; start: string; end: string;
};
export type MetricSeries = { subject: HistorySubject | HistoryDataset | FixedFactorHistory; metric: HistoryMetric };
export type MetricPlotSeries = {
  underwater?: boolean;
  id: string; name: string; unit: HistoryUnit; unitLabel?: string; color?: string; colorNegative?: string; bounds?: [number, number]; chart: NonNullable<HistoryMetric["chart"]>;
  points: readonly [string, number | null][];
};

export const historyUnits: Record<HistoryUnit, string> = {
  number: "数值", percent: "%", points: "百分点", amount: "亿元", money: "元", eps: "元／股",
  rank: "名次", count: "计数", price: "元", index: "点", volume: "成交量",
};
const numeric = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const fraction = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 4 });
const compactNumber = new Intl.NumberFormat("zh-CN", { notation: "compact", maximumFractionDigits: 2 });

export function formatHistoryValue(value: number | null | undefined, unit: HistoryUnit, axis = false) {
  if (value == null || !Number.isFinite(value)) return "—";
  if (unit === "percent") return fraction.format(value);
  if (unit === "points") return numeric.format(value * 100);
  if (unit === "amount") return axis ? numeric.format(value / 1e8) : `${compactNumber.format(value)}元`;
  if (axis && (unit === "volume" || unit === "money")) return compactNumber.format(value);
  return numeric.format(value);
}

const datasetIds = new WeakMap<readonly HistoryPoint[], number>();
let nextDatasetId = 0;

export function metricSourceId(subject: MetricSeries["subject"]) {
  if ("scope" in subject) return JSON.stringify([subject.scope, subject.symbol, subject.kind, subject.instrumentId, subject.trend, subject.asOf,
    subject.adjustment, subject.adjustmentAnchor]);
  if ("source" in subject) return JSON.stringify([subject.source, subject.configurationId, subject.datasetId, subject.symbol, subject.factor]);
  if (subject.id) return `dataset:${subject.id}`;
  let id = datasetIds.get(subject.points);
  if (id === undefined) {
    id = nextDatasetId++;
    datasetIds.set(subject.points, id);
  }
  return `local:${id}`;
}

export function metricSeriesId({ subject, metric }: MetricSeries) {
  return `${metricSourceId(subject)}:${metric.key}`;
}

export function distinctMetricSeries(items: readonly MetricSeries[]) {
  return [...new Map(items.map((item) => [metricSeriesId(item), item])).values()];
}

export function dateCoveredByDataset(dataset: HistoryDataset) {
  return dataset.points.reduce((last, row) => row.date > last ? row.date : last, "");
}

export function metricPlotSeries(item: MetricSeries, points: readonly HistoryPoint[], label?: string): MetricPlotSeries {
  const { subject, metric } = item;
  const scope = "scope" in subject ? subject.scope : undefined;
  const separated = scope === "residual" || scope === "peers";
  let lastDetail: string | null | undefined;
  const values = new Map<string, number | null>();
  for (const point of points) {
    const value = point.values[metric.key];
    // 行业归属切换时留出断点，且同日发布的空值不覆盖有效值。
    if (separated && values.size > 0 && point.detail !== lastDetail) values.set(point.date, null);
    else if (typeof value === "number" && Number.isFinite(value)) values.set(point.date, value);
    else if (!values.has(point.date)) values.set(point.date, null);
    lastDetail = point.detail;
  }
  return {
    id: metricSeriesId(item), name: label ?? `${subject.name} · ${metric.label}`, unit: metric.unit, unitLabel: metric.unitLabel, bounds: metric.bounds,
    chart: metric.chart ?? (scope === "events" || metric.unit === "count" || metric.unit === "amount" ? "bar"
      : scope === "annual" || scope === "quarterly" || scope === "reports" ? "points" : "line"),
    points: [...values.entries()].sort(([a], [b]) => a.localeCompare(b)),
  };
}
