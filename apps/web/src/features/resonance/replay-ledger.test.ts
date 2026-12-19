import { expect, it } from "vitest";
import { dividendLedger, type DividendResult } from "./dividend-history";

const data: DividendResult = {
  version: "test",
  capital: 100000,
  coverage: { start: "2014-01-03", end: "2026-12-15" },
  positions: [[], [["600000.SH", 100, 10]], [], []],
  annual: 1,
  drawdown: 0,
  daily: [
    ["2026-10-08", 100000, 0, 0, 100000, 0, 0, 0],
    ["2026-10-09", 101000, 0, 0, 101000, 0, 20, 0, 0, 2],
    ["2026-10-12", 100500, 0, 0, 100500, 0, 25, 0, 0, 3],
    ["2026-10-13", 103000, 0, 0, 103000, 0, 30, 0, 0, 4],
  ],
  orders: [
    ["2026-10-08", "2026-10-09", "600000.SH", 100, 10, 5, "成交"],
    ["2026-10-09", "2026-10-12", "600000.SH", -100, 9, 5, "成交", -100, 8.9, -110, 10],
    ["2026-10-09", "2026-10-12", "000001.SZ", 0, null, 0, "停牌", 200, 12],
    ["2026-10-12", "2026-10-13", "000001.SZ", 100, 10, 5, "成交"],
  ],
};
it("红利回放直接展示空仓重算的本金、每日持仓和委托计划", () => {
  const result = dividendLedger(data, "DIV-P12-M");
  expect(result.capital).toBe(100000);
  expect(result.days[0].positions).toEqual([]);
  expect(result.days[1].positions?.[0]).toMatchObject({ symbol: "600000.SH", qty: 100 });
  expect(result.days[1].signals[1]).toMatchObject({ qty: 200, side: "买入" });
  expect(result.costs).toBe(30);
  expect(result.interest).toBe(4);
  expect(result.fills).toHaveLength(4);
  expect(result.fills[1]).toMatchObject({
    side: "卖出",
    qty: 100,
    signal: "2026-10-09",
    profit: -110,
    close: 10,
  });
  expect(result.fills[2]).toMatchObject({ price: null, qty: 0, status: "停牌", planned: 200, guard: 12 });
});
