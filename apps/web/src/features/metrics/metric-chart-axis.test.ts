import { expect, it } from "vitest";

import { chartCategoryDates, chartCategoryPositions, chartCategoryTime, chartDayTime, clampChartWindow, observedChartRange } from "./metric-chart-axis";
import type { MetricPlotSeries } from "./metric-series";

const range = { start: "2026-09-29", end: "2026-10-11" };

function plot(chart: MetricPlotSeries["chart"], points: MetricPlotSeries["points"]): MetricPlotSeries {
  return { id: chart, name: chart, chart, unit: "number", points };
}

it("柱图与叠加线共用实际观测日，休市不占位并保留交易日缺值", () => {
  const bars = plot("bar", [["2026-09-29", 3], ["2026-09-30", null], ["2026-10-08", 0]]);
  const line = plot("line", [["2026-09-29", 2], ["2026-10-09", 5], ["2026-10-12", 6]]);
  expect(chartCategoryDates([bars, line], range)).toEqual(["2026-09-29", "2026-09-30", "2026-10-08", "2026-10-09"]);
  expect(chartCategoryDates([line], range)).toEqual([]);
  expect(chartCategoryDates([line], range, true)).toEqual(["2026-09-29", "2026-10-09"]);
});

it("首次从自然月边界定位，历史前插后仍按原始日期恢复视窗", () => {
  const recent = ["2026-09-30", "2026-10-08", "2026-10-09"].map(chartDayTime);
  const window = { start: chartDayTime("2026-10-01"), end: chartDayTime("2026-10-11") };
  expect(chartCategoryPositions(recent, window)).toEqual({ start: 1, end: 2 });
  const expanded = [chartDayTime("2026-09-29"), ...recent];
  expect(chartCategoryPositions(expanded, window)).toEqual({ start: 2, end: 3 });
  expect(chartCategoryTime(expanded, 2)).toBe(chartDayTime("2026-10-08"));
  expect(chartCategoryTime(expanded, 99)).toBe(chartDayTime("2026-10-09"));
});

it("共轴图保留周末实际披露，单个观测也可浏览", () => {
  const dates = chartCategoryDates([plot("bar", [["2026-10-10", 1]])], range);
  expect(dates).toEqual(["2026-10-10"]);
  expect(chartCategoryPositions(dates.map(chartDayTime), { start: chartDayTime(range.start), end: chartDayTime(range.end) }))
    .toEqual({ start: 0, end: 0 });
});

it("最早边界使用任一序列的首个有效值，保留中间缺值和合法的零值", () => {
  const bars = plot("bar", [["2026-09-29", null], ["2026-10-08", null], ["2026-10-09", 5]]);
  const line = plot("line", [["2026-09-28", 4], ["2026-09-30", 0], ["2026-10-09", 6]]);
  const observed = observedChartRange([bars, line], range, true);
  expect(observed).toEqual({ start: "2026-09-30", end: range.end });
  expect(chartCategoryDates([bars, line], observed)).toEqual(["2026-09-30", "2026-10-08", "2026-10-09"]);
});

it("全空区间仍可补页，确认没有更早数据后收起可拖动范围", () => {
  const plots = [plot("line", [["2026-09-30", null], ["2026-10-09", Number.NaN]])];
  expect(observedChartRange(plots, range, true)).toEqual(range);
  expect(observedChartRange(plots, range, false)).toEqual({ start: range.end, end: range.end });
});

it("拖过边界时停在边界并保留当前视窗宽度", () => {
  expect(clampChartWindow({ start: -5, end: 5 }, 0, 20)).toEqual({ start: 0, end: 10 });
  expect(clampChartWindow({ start: 17, end: 27 }, 0, 20)).toEqual({ start: 10, end: 20 });
  expect(clampChartWindow({ start: -10, end: 50 }, 0, 20)).toEqual({ start: 0, end: 20 });
  expect(clampChartWindow({ start: 0, end: 3 }, 0, 0)).toEqual({ start: 0, end: 0 });
});
