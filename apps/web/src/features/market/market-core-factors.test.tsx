import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";

import { MarketCoreFactors } from "./market-core-factors";

it("展开核心因子和行业明细时分别保留质量状态与数值单位", async () => {
  render(<MarketCoreFactors data={{
    version: "market-core-factors/v1", quality_passed: false, blocking_factors: ["Market_Slope20"],
    factors: [
      { definition: { id: "Market_Slope20", label: "等权回归斜率 20", sessions: 20, priority: "P0",
        scope: "market", unit: "per_day", source: "全市场等权指数" },
      value: null, status: "invalid", observed: 0, required: 1 },
      { definition: { id: "Sector_RS20", label: "行业相对等权超额", sessions: 20, priority: "P0",
        scope: "industry", unit: "points", source: "申万一级行业与全市场等权" },
      value: null, status: "available", observed: 31, required: 25 },
    ],
    industries: [{ symbol: "801780.SI", name: "银行", rs20: { value: 0.08, status: "available" },
      persistence10: { value: null, status: "missing" } }],
  }} />);
  expect(screen.queryByRole("table")).toBeNull();
  fireEvent.click(screen.getByText("核心因子"));
  const market = await screen.findByRole("table", { name: "市场环境核心因子" });
  expect(within(market).getByText("Market_Slope20")).toBeTruthy();
  expect(within(market).getByText("越界")).toBeTruthy();
  expect(within(market).getByText("31 个行业 · 最低 25")).toBeTruthy();
  fireEvent.click(screen.getByText("行业因子明细"));
  const industry = await screen.findByRole("table", { name: "行业相对强度与持续率" });
  expect(within(industry).getByText("+8.00 个百分点")).toBeTruthy();
  expect(within(industry).getByText("待补齐")).toBeTruthy();
});
