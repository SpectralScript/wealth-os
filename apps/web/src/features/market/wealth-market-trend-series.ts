import { HistogramSeries, LineSeries, LineStyle, type AutoscaleInfoProvider, type IChartApi, type ISeriesApi, type PriceFormatBuiltIn } from "lightweight-charts";

import { formatTrendAcceleration, formatTrendQuality, formatTrendSlope } from "./market-trend-presentation";
import type { MarketTrendSettings } from "./market-trend-settings";
import { finiteMarketValue, marketChartTime, type WealthMarketChartRow } from "./wealth-market-chart-data";

const maColors = ["#8854b7", "#226cba", "#a3691e", "#138078", "#b63768", "#62697a"];
const slopeColors = ["#8854b7", "#226cba", "#a3691e"];

function trace(
  points: readonly WealthMarketChartRow[], label: string, color: string, value: (row: WealthMarketChartRow) => number | null | undefined,
) {
  return { label, color, value, populated: points.some((row) => finiteMarketValue(value(row))) };
}

export function marketTrendPlots(points: readonly WealthMarketChartRow[], settings: MarketTrendSettings | undefined, daily = true, basic = false) {
  const qualityWindow = !basic && settings && settings.qualityPeriod !== "off" ? settings.slopes[Number(settings.qualityPeriod)] : undefined;
  return {
    ma: settings?.ma.flatMap(({ window, visible }, i) => visible ? [
      trace(points, `MA${window}`, maColors[i], (row) => row.moving_averages?.[window] ?? row.trend?.moving_averages[window]),
    ] : []) ?? [],
    slopes: !basic && settings?.showSlopes ? settings.slopes.map((window, i) =>
      trace(points, `Slope${window}`, slopeColors[i], (row) => row.trend?.slopes[window]),
    ) : [],
    acceleration: !basic && settings?.showAcc ? trace(
      points, `ACC ${settings.acc.join("−")}`, "#166f63", (row) => row.trend?.acceleration,
    ) : null,
    quality: qualityWindow === undefined ? [] : [
      trace(points, `R² ${qualityWindow} ${daily ? "日" : "期"}`, "#8854b7", (row) => row.trend?.regression_r2?.[qualityWindow]),
      trace(points, `ER ${qualityWindow} ${daily ? "日" : "期"}`, "#166f63", (row) => row.trend?.efficiency_ratio?.[qualityWindow]),
    ],
  };
}

export type MarketTrendPlots = ReturnType<typeof marketTrendPlots>;
export type MarketTrendPane = "slopes" | "acceleration" | "quality";
export type MarketIndicatorPane = "volume" | "amount" | MarketTrendPane;
export type MarketPaneLocation = { id: MarketIndicatorPane; index: number };

function lineData(points: readonly WealthMarketChartRow[], series: ReturnType<typeof trace>) {
  return points.map((row) => {
    const value = series.value(row);
    const time = marketChartTime(row.trade_date);
    return finiteMarketValue(value) ? { time, value } : { time };
  });
}

export const includeZero: AutoscaleInfoProvider = (base) => {
  const info = base();
  if (!info?.priceRange) return info;
  return { ...info, priceRange: {
    minValue: Math.min(0, info.priceRange.minValue),
    maxValue: Math.max(0, info.priceRange.maxValue),
  } };
};

export function createMarketTrendSeries(
  chart: IChartApi,
  plots: MarketTrendPlots,
  {
    startPane, priceFormat, axis, rise, fall,
  }: { startPane: number; priceFormat: PriceFormatBuiltIn; axis: string; rise: string; fall: string },
) {
  const handles: (ISeriesApi<"Line"> | ISeriesApi<"Histogram">)[] = [];
  const writers: ((points: readonly WealthMarketChartRow[]) => void)[] = [];
  const panes: MarketPaneLocation[] = [];
  function writeLine(line: ISeriesApi<"Line">, plot: ReturnType<typeof trace>) {
    handles.push(line);
    writers.push((points) => line.setData(lineData(points, plot)));
  }
  const overlay = { lineWidth: 1 as const, priceLineVisible: false, lastValueVisible: false };
  for (const series of plots.ma.filter((item) => item.populated)) {
    writeLine(chart.addSeries(LineSeries, { ...overlay, color: series.color, priceFormat }), series);
  }
  function addPane(id: MarketTrendPane, pane: number) {
    panes.push({ id, index: pane });
    chart.priceScale("right", pane).applyOptions({ scaleMargins: { top: 0.34, bottom: 0.1 } });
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
      writeLine(line, series);
      if (index === 0) line.createPriceLine({ price: 0, color: axis, lineStyle: LineStyle.Dashed, axisLabelVisible: false });
    }
    addPane("slopes", pane);
    pane++;
  }
  const acceleration = plots.acceleration;
  if (acceleration?.populated) {
    const acc = chart.addSeries(HistogramSeries, {
      base: 0, priceLineVisible: false, lastValueVisible: false,
      priceFormat: { type: "custom", minMove: 0.00001, formatter: formatTrendAcceleration },
    }, pane);
    handles.push(acc);
    writers.push((points) => acc.setData(lineData(points, acceleration).map((item) =>
      item.value === undefined ? item : { ...item, color: item.value > 0 ? rise : item.value < 0 ? fall : axis },
    )));
    addPane("acceleration", pane);
    pane++;
  }
  const qualitySeries = plots.quality.filter((item) => item.populated);
  if (qualitySeries.length) {
    for (const series of qualitySeries) {
      const line = chart.addSeries(LineSeries, {
        ...overlay, color: series.color, lineWidth: 2,
        lineStyle: series === plots.quality[0] ? LineStyle.Solid : LineStyle.Dashed,
        priceFormat: { type: "custom", minMove: 0.01, formatter: formatTrendQuality },
      }, pane);
      writeLine(line, series);
    }
    addPane("quality", pane);
    chart.priceScale("right", pane).setVisibleRange({ from: 0, to: 1 });
  }
  return {
    panes,
    update: (points: readonly WealthMarketChartRow[]) => writers.forEach((write) => write(points)),
    remove: () => handles.reverse().forEach((series) => chart.removeSeries(series)),
  };
}
