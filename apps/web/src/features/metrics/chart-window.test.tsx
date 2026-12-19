import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";

import { chartPeriods, windowStats } from "./chart-window";
import { MetricSeriesChart } from "./metric-series-chart";
import { ReturnCalendar } from "./return-calendar";
import { DivergingValue } from "./diverging-value";

it("快捷区间按自然月末截取，只列出已覆盖的范围", () => {
  expect(chartPeriods({ start: "2024-01-02", end: "2024-03-31" })).toEqual([
    { label: "近1月", start: "2024-02-29" }, { label: "全部", start: "2024-01-02" },
  ]);
  expect(chartPeriods({ start: "2023-06-01", end: "2024-03-31" })).toContainEqual(
    { label: "今年", start: "2024-01-01" },
  );
});

it("可见区间按日期读数，保留零值并排除区间外及缺失的观测", () => {
  const range = { start: "2026-03-01", end: "2026-04-01" };
  expect(windowStats([
    ["2026-02-28", 200], ["2026-03-08", null], ["2026-04-01", -2],
    ["2026-03-01", 0], ["2026-03-02", 4], ["2026-03-31", NaN],
  ], range)).toEqual({
    count: 3, first: ["2026-03-01", 0], last: ["2026-04-01", -2],
    high: ["2026-03-02", 4], low: ["2026-04-01", -2],
  });
  expect(windowStats([["2026-03-01", null]], range).count).toBe(0);
});

it("月度收益不补缺失月份，也不推算未提供的年收益", () => {
  render(<ReturnCalendar returns={new Map([["2025-01", 0], ["2025-03", 0.25], ["2025-04", -0.12]])} />);
  const calendar = within(screen.getByRole("table", { name: "月度收益" }));
  expect(screen.getByText("持平 1 个月")).toBeTruthy();
  expect(screen.getByText("最高月收益 · 2025-03")).toBeTruthy();
  expect(calendar.queryByText("年收益")).toBeNull();
  expect(calendar.getAllByRole("cell").slice(0, 4).map((cell) => cell.textContent))
    .toEqual(["0.00%", "—", "+25.00%", "-12.00%"]);
});

it("相关性与风险贡献使用对称的零点，空值与零贡献分开显示", () => {
  const { rerender, container } = render(<DivergingValue limit={1} value={-0.5} />);
  expect(container.querySelector<HTMLElement>("[style]")?.style.width).toBe("25%");
  rerender(<DivergingValue limit={0} value={0} percent />);
  expect(screen.getByText("0.00%")).toBeTruthy();
  rerender(<DivergingValue limit={1} value={null} />);
  expect(container.textContent).toBe("—");
});

it("隐藏不同单位的序列后合并绘图空间，日期不变且统计只保留显示项", () => {
  const days = ["2026-01-01", "2026-03-01"];
  render(<MetricSeriesChart label="净值回撤联动" fullRange tradingSessions range={{ start: days[0], end: days[1] }}
    plots={[
      { id: "nav", name: "净值", unit: "number", chart: "line", points: [[days[0], 1], [days[1], 1.1]] },
      { id: "drawdown", name: "水下回撤", unit: "percent", chart: "area", points: [[days[1], -0.02]] },
    ]} />);
  const region = screen.getByRole("region", { name: "净值回撤联动" });
  const height = parseInt(region.style.height);
  fireEvent.click(screen.getByRole("button", { name: "区间统计" }));
  const toggle = screen.getByRole("button", { name: "水下回撤" });
  fireEvent.click(toggle);
  expect(parseInt(region.style.height)).toBeLessThan(height);
  expect(screen.getByLabelText("当前可见日期").textContent).toBe(days.join(" 至 "));
  expect(within(screen.getByRole("table")).queryByText("水下回撤")).toBeNull();
  fireEvent.click(toggle);
  expect(parseInt(region.style.height)).toBe(height);
  expect(within(screen.getByRole("table")).getByText("水下回撤")).toBeTruthy();
});

it("双日期对照按实际观测移动，百分比相减显示百分点，异步序列不使用邻近值", () => {
  const [a, b, c] = ["2026-03-06", "2026-03-09", "2026-03-11"];
  render(<MetricSeriesChart label="累计收益" fullRange range={{ start: a, end: c }} plots={[
    { id: "return", name: "组合", unit: "percent", chart: "line", points: [[a, 0], [b, -0.02], [c, 0.03]] },
    { id: "index", name: "基准", unit: "percent", chart: "line", points: [[a, 0.01], [c, 0.02]] },
  ]} />);
  fireEvent.click(screen.getByRole("button", { name: "两日对照" }));
  const table = within(screen.getByRole("table", { name: "两日指标对照" }));
  expect(table.getByText("+3 个百分点")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "起点后一日" }));
  expect(table.getByText("+5 个百分点")).toBeTruthy();
  expect(table.getAllByText("—")).toHaveLength(2);
  fireEvent.click(screen.getByRole("button", { name: "基准" }));
  expect(table.queryByText("基准")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "终点前一日" }));
  expect(table.getByText("0 个百分点")).toBeTruthy();
});
