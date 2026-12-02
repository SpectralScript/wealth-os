import { historyUnits, metricSourceId, type HistoryPoint, type MetricPlotSeries, type MetricSeries } from "@/features/metrics/metric-series";

type AddedPane = { id: string; title: string; unit: string; shortTitle?: string; aboveBuiltIns?: boolean };
export type MarketIndicatorPlot = MetricPlotSeries & {
  pane: AddedPane | null;
  label: string;
  shortLabel?: string;
  subjectName: string;
  description: string;
  zeroBaseline?: boolean;
  lineStyle?: "solid" | "dashed";
  breakAtMinuteGaps?: boolean;
  sampleCounts?: ReadonlyMap<string, number>;
  supplementalReadings?: readonly {
    label: string;
    shortLabel: string;
    unit: MetricPlotSeries["unit"];
    values: ReadonlyMap<string, number>;
  }[];
};

export function alignFactorAvailability(points: readonly HistoryPoint[]) {
  return points.map((point) => point.availableOn && point.availableOn > point.date
    ? { ...point, date: point.availableOn } : point);
}

export function isMarketPriceOverlay(item: MetricSeries, priceSourceId: string, sourceId: string) {
  return sourceId === priceSourceId && (item.metric.unit === "price" || item.metric.unit === "index") &&
    /^(close|open|high|low|previousClose|ma\d+|high\d+)$/.test(item.metric.key);
}

export function marketSeriesPlacement(item: MetricSeries, priceSourceId: string, hasTrendSettings: boolean) {
  const id = metricSourceId(item.subject);
  const { key } = item.metric;
  if (id === priceSourceId && (/^(open|high|low|close|previousClose|volume|amount)$/.test(key)
    || (hasTrendSettings && /^(ma\d+|slope\d+|fit\d+|efficiency\d+|acceleration)$/.test(key)))) return "built-in";
  return isMarketPriceOverlay(item, priceSourceId, id) ? "main" : "pane";
}

export function marketIndicatorPlot(item: MetricSeries, plot: MetricPlotSeries, priceSourceId: string): MarketIndicatorPlot {
  const { metric, subject } = item;
  const price = "scope" in subject && subject.scope === "price";
  const macd = price && /^macd(Dif|Dea|Histogram)$/.test(metric.key);
  const relative = price && /^relative\d+$/.test(metric.key);
  const family = macd ? "macd" : relative ? "relative-to-csi300" : metric.key;
  const label = metric.label;
  return {
    ...plot, label, subjectName: subject.name,
    description: metric.description ?? ("points" in subject ? subject.description
      : "source" in subject ? `取自已锁定的固定因子数据集，沿用该版本的指标定义和单位。因子代码 ${subject.factor}。以样本日和可知日中较晚的日期定位，遇休市顺延。`
        : `取自 ${subject.name} 的标准数据序列，沿用「${label}」的原始统计口径。`),
    pane: isMarketPriceOverlay(item, priceSourceId, metricSourceId(subject)) ? null : {
      id: `${metricSourceId(subject)}:pane:${family}:${plot.unit}:${plot.unitLabel ?? ""}`,
      title: macd ? "指数平滑异同平均线 MACD" : relative ? "相对沪深 300 收益" : label,
      unit: macd ? historyUnits[plot.unit] : plot.unitLabel ?? historyUnits[plot.unit],
      shortTitle: macd ? "MACD" : price && metric.key === "atr20" ? "平均真实波幅 ATR20" : undefined,
    },
  };
}

export function marketIndicatorPanes(plots: readonly MarketIndicatorPlot[]) {
  const panes = new Map<string, AddedPane & { indices: number[] }>();
  for (const [index, { pane }] of plots.entries()) {
    if (!pane) continue;
    const current = panes.get(pane.id);
    if (current) current.indices.push(index);
    else panes.set(pane.id, { ...pane, indices: [index] });
  }
  return panes;
}

export function alignMarketPlot(plot: Pick<MetricPlotSeries, "points">, dates: readonly string[]) {
  let index = 0;
  let inBucket: number | null = null;
  return dates.map((time) => {
    inBucket = null;
    while (index < plot.points.length && plot.points[index][0] <= time) {
      inBucket = plot.points[index][1];
      index++;
    }
    return inBucket == null ? { time } : { time, value: inBucket };
  });
}
