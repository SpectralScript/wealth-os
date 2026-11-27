import { HistogramSeries, LineSeries, LineStyle, type AutoscaleInfoProvider, type IChartApi, type PriceFormatBuiltIn } from "lightweight-charts";

import { formatTrendAcceleration, formatTrendQuality, formatTrendSlope } from "./market-trend-presentation";
import type { MarketTrendSettings } from "./market-trend-settings";
import { finiteMarketValue, type WealthMarketChartRow } from "./wealth-market-chart-data";

const maColors = ["#8854b7", "#226cba", "#a3691e", "#138078", "#b63768", "#62697a"];
const slopeColors = ["#8854b7", "#226cba", "#a3691e"];

function trace(
  points: readonly WealthMarketChartRow[], label: string, color: string, value: (row: WealthMarketChartRow) => number | null | undefined,
) {
  return { label, color, value, populated: points.some((row) => finiteMarketValue(value(row))) };
}

export function marketTrendPlots(points: readonly WealthMarketChartRow[], settings: MarketTrendSettings | undefined) {
  const qualityWindow = settings && settings.qualityPeriod !== "off" ? settings.slopes[Number(settings.qualityPeriod)] : undefined;
  return {
    ma: settings?.ma.flatMap(({ window, visible }, i) => visible ? [
      trace(points, `MA${window}`, maColors[i], (row) => row.trend?.moving_averages[window]),
    ] : []) ?? [],
    slopes: settings?.showSlopes ? settings.slopes.map((window, i) =>
      trace(points, `Slope${window}`, slopeColors[i], (row) => row.trend?.slopes[window]),
    ) : [],
    acceleration: settings?.showAcc ? trace(
      points, `ACC ${settings.acc.join("−")}`, "#166f63", (row) => row.trend?.acceleration,
    ) : null,
    quality: qualityWindow === undefined ? [] : [
      trace(points, `R² ${qualityWindow} 日`, "#8854b7", (row) => row.trend?.regression_r2?.[qualityWindow]),
      trace(points, `ER ${qualityWindow} 日`, "#166f63", (row) => row.trend?.efficiency_ratio?.[qualityWindow]),
    ],
  };
}

export type MarketTrendPlots = ReturnType<typeof marketTrendPlots>;

function lineData(points: readonly WealthMarketChartRow[], series: ReturnType<typeof trace>) {
  return points.map((row) => {
    const value = series.value(row);
    return finiteMarketValue(value) ? { time: row.trade_date, value } : { time: row.trade_date };
  });
}

const includeZero: AutoscaleInfoProvider = (base) => {
  const info = base();
  if (!info?.priceRange) return info;
  return { ...info, priceRange: {
    minValue: Math.min(0, info.priceRange.minValue),
    maxValue: Math.max(0, info.priceRange.maxValue),
  } };
};

export function addMarketTrendSeries(
  chart: IChartApi,
  points: readonly WealthMarketChartRow[],
  plots: MarketTrendPlots,
  {
    startPane, priceFormat, axis, rise, fall,
  }: { startPane: number; priceFormat: PriceFormatBuiltIn; axis: string; rise: string; fall: string },
) {
  const overlay = { lineWidth: 1 as const, priceLineVisible: false, lastValueVisible: false };
  for (const series of plots.ma.filter((item) => item.populated)) {
    chart.addSeries(LineSeries, { ...overlay, color: series.color, priceFormat }).setData(lineData(points, series));
  }
  let pane = startPane;
  const slopeSeries = plots.slopes.filter((item) => item.populated);
  if (slopeSeries.length) {
    for (const [index, series] of slopeSeries.entries()) {
      const line = chart.addSeries(LineSeries, {
        ...overlay, color: series.color, lineWidth: 2,
        priceFormat: { type: "custom", minMove: 0.00001, formatter: formatTrendSlope },
        autoscaleInfoProvider: includeZero,
      }, pane);
      line.setData(lineData(points, series));
      if (index === 0) line.createPriceLine({ price: 0, color: axis, lineStyle: LineStyle.Dashed, axisLabelVisible: false });
    }
    chart.panes()[pane]?.setStretchFactor(0.35);
    pane++;
  }
  if (plots.acceleration?.populated) {
    const acc = chart.addSeries(HistogramSeries, {
      base: 0, priceLineVisible: false, lastValueVisible: false,
      priceFormat: { type: "custom", minMove: 0.00001, formatter: formatTrendAcceleration },
    }, pane);
    acc.setData(lineData(points, plots.acceleration).map((item) =>
      item.value === undefined ? item : { ...item, color: item.value > 0 ? rise : item.value < 0 ? fall : axis },
    ));
    chart.panes()[pane]?.setStretchFactor(0.3);
    pane++;
  }
  const qualitySeries = plots.quality.filter((item) => item.populated);
  if (qualitySeries.length) {
    for (const series of qualitySeries) {
      chart.addSeries(LineSeries, {
        ...overlay, color: series.color, lineWidth: 2,
        lineStyle: series === plots.quality[0] ? LineStyle.Solid : LineStyle.Dashed,
        priceFormat: { type: "custom", minMove: 0.01, formatter: formatTrendQuality },
      }, pane).setData(lineData(points, series));
    }
    chart.priceScale("right", pane).setVisibleRange({ from: 0, to: 1 });
    chart.panes()[pane]?.setStretchFactor(0.35);
  }
}
