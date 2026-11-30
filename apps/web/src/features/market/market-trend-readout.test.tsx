import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";

import { AddedMarketIndicatorLegend, MarketIndicatorLegend } from "./market-trend-readout";
import { defaultMarketTrend } from "./market-trend-settings";
import type { WealthMarketChartRow } from "./wealth-market-chart-data";
import { marketTrendPlots } from "./wealth-market-trend-series";

it("趋势质量图例按选中日展示数值，保留零值和缺失值的区别", async () => {
  const trend = {
    moving_averages: {}, slopes: {}, acceleration: null, ma_alignment: null, ma_repair: null,
    slope_regime: null, acceleration_regime: null,
  };
  const latest = {
    trade_date: "2026-11-27", close: 11,
    trend: { ...trend, regression_r2: { 20: 0.72 }, efficiency_ratio: { 20: 0.32 } },
  } satisfies WealthMarketChartRow;
  const previous = {
    trade_date: "2026-11-26", close: 10,
    trend: { ...trend, regression_r2: { 20: 0 }, efficiency_ratio: { 20: null } },
  } satisfies WealthMarketChartRow;
  const plots = marketTrendPlots([previous, latest], defaultMarketTrend);
  const { rerender } = render(<MarketIndicatorLegend pane="quality" row={latest} plots={plots} />);
  const group = screen.getByRole("group", { name: "趋势质量" });
  expect(within(group).getByText("0.72")).toBeTruthy();
  expect(within(group).getByText("0.32")).toBeTruthy();

  rerender(<MarketIndicatorLegend pane="quality" row={previous} plots={plots} compact />);
  expect(within(group).getByText("0.00")).toBeTruthy();
  expect(within(group).queryByText("ER 20 日")).toBeNull();
  fireEvent.click(within(group).getByRole("button", { name: "查看趋势质量说明" }));
  const help = await screen.findByRole("dialog", { name: "趋势质量说明" });
  expect(within(help).getByText(previous.trade_date)).toBeTruthy();
  expect(within(help).getByText("ER 20 日")).toBeTruthy();
  expect(within(help).getByText("—")).toBeTruthy();
  expect(within(help).getByText("线性拟合较弱")).toBeTruthy();
  expect(within(help).getByText(/有效日线/)).toBeTruthy();
});

it("新副图共享图例，说明包含标的、单位和日期口径", async () => {
  const pane = { id: "atr", title: "平均真实波幅 ATR20", unit: "元" };
  const plot = { id: "atr-20", name: pane.title, label: pane.title, subjectName: "浦发银行", unit: "price" as const,
    chart: "line" as const, pane, points: [], description: "衡量最近 20 日包含跳空的价格波动。" };
  render(<AddedMarketIndicatorLegend pane={pane} date="2026-11-27" daily={false} compact
    series={[{ plot, value: 0.26, color: "currentColor" }]} />);
  const group = screen.getByRole("group", { name: "平均真实波幅 ATR20 · 浦发银行" });
  expect(within(group).getByText("0.26")).toBeTruthy();
  fireEvent.click(within(group).getByRole("button", { name: "查看平均真实波幅 ATR20说明" }));
  const help = await screen.findByRole("dialog", { name: "平均真实波幅 ATR20说明" });
  expect(within(help).getByText("浦发银行")).toBeTruthy();
  expect(within(help).getByText("元")).toBeTruthy();
  expect(within(help).getByText("2026-11-27")).toBeTruthy();
  expect(within(help).getByText(/最后一笔观测/)).toBeTruthy();
  expect(within(help).getByText(/包含跳空/)).toBeTruthy();
});
