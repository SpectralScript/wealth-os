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

it("成交量和成交额分别显示所选分钟的三条均线与计算口径", async () => {
  const row = {
    trade_date: "2026-11-27T02:30:00Z", close: 11, volume: 15, amount: 600,
    turnover_averages: { volume: { 5: 20, 10: 25, 20: 30 }, amount: { 5: 0, 10: 800, 20: null } },
  } satisfies WealthMarketChartRow;
  const plots = marketTrendPlots([row], defaultMarketTrend);
  render(<>
    <MarketIndicatorLegend pane="volume" row={row} plots={plots} volumeUnit="股" daily={false} minuteLabel="11/27 10:30" compact />
    <MarketIndicatorLegend pane="amount" row={row} plots={plots} amountUnit="原币" daily={false} minuteLabel="11/27 10:30" compact />
  </>);
  const volume = screen.getByRole("group", { name: "成交量" });
  const amount = screen.getByRole("group", { name: "成交额" });
  expect(within(volume).getAllByRole("definition").map((value) => value.textContent)).toEqual(["20", "25", "30"]);
  expect(within(amount).getAllByRole("definition").map((value) => value.textContent)).toEqual(["0", "800", "—"]);
  fireEvent.click(within(amount).getByRole("button", { name: "查看成交额说明" }));
  const help = await screen.findByRole("dialog", { name: "成交额说明" });
  expect(within(help).getByText("11/27 10:30")).toBeTruthy();
  expect(within(help).getByText(/分钟 K 线.*算术平均/)).toBeTruthy();
  expect(within(help).getByText(/有效数据不足/)).toBeTruthy();
});

it("日 K 成交量说明显示所选交易日和精确均量，便于复核前一日 MA20", async () => {
  const row = {
    trade_date: "2026-12-09", close: 26, volume: 17692778,
    turnover_averages: { volume: { 5: null, 10: 0, 20: 13028169.2 }, amount: {} },
  } satisfies WealthMarketChartRow;
  const plots = marketTrendPlots([row], defaultMarketTrend);
  render(<MarketIndicatorLegend pane="volume" row={row} plots={plots} volumeUnit="股" />);
  const group = screen.getByRole("group", { name: "成交量" });
  expect(within(group).queryByText("13,028,169.2")).toBeNull();
  fireEvent.click(within(group).getByRole("button", { name: "查看成交量说明" }));
  const help = await screen.findByRole("dialog", { name: "成交量说明" });
  expect(within(help).getByText(row.trade_date)).toBeTruthy();
  expect(within(help).getAllByRole("definition").map((value) => value.textContent)).toEqual(["—", "0", "13,028,169.2"]);
  expect(within(help).getByText(/信号日前一交易日的成交量 MA20/)).toBeTruthy();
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
