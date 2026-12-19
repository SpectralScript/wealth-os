import { expect, it } from "vitest";
import { performanceRows } from "./account-performance";
import { emptySeed, seedReady, seedPayload } from "./live-start";

it("扣除启动后的出入金，保留亏损和零盈亏", () => {
  const rows = performanceRows(
    [
      { day: "2026-01-01", equity: 150, basis: { net_flow: 80 } },
      { day: "2026-01-02", equity: 122, basis: { net_flow: 60 } },
      { day: "2026-01-03", equity: 129 },
      { day: "2026-01-04", equity: 140, basis: { net_flow: 60 } },
    ],
    100,
    30,
  );
  expect(rows.map((r) => [r.profit, r.change])).toEqual([
    [0, 0],
    [-8, -8],
    [null, null],
    [10, null],
  ]);
  expect(
    performanceRows([{ day: "2026-01-01", equity: 150, basis: { net_flow: 80 } }], 100)[0].profit,
  ).toBeNull();
});
it("小额起点不套用历史资金档位，期初持仓必须早于起始日", () => {
  const seed = { ...emptySeed, cash: "0.01", start: "2025-01-01" };
  expect(seedReady(seed, false)).toBe(true);
  expect(seedPayload(seed, false)).toMatchObject({ cash: "0.01", start_on: "2025-01-01" });
  expect(seedReady({ ...seed, start: "9999-12-31" }, false)).toBe(false);
  expect(
    seedReady(
      {
        ...seed,
        stocks: [{ symbol: "600000", bought: seed.start, cost: "1", price: "1", qty: "1", available: "" }],
      },
      false,
    ),
  ).toBe(false);
});

it("纯出入金不产生收益和回撤，缺失资金依据后不拼接净值", () => {
  const rows = performanceRows(
    [100, 200, 180, 80, 88, 99].map((equity, i) => ({
      equity,
      day: String(i),
      basis: i === 5 ? undefined : { net_flow: [0, 100, 100, 0, 0][i] },
    })),
    100,
    0,
  );
  expect(rows[1].nav).toBe(1);
  expect(rows[3].drawdown).toBeCloseTo(-0.1);
  expect(rows[4].nav).toBeCloseTo(0.99);
  expect(rows[5].nav).toBeNull();
});
it("空仓融资策略可按零融资额度启动", () => {
  const seed = { ...emptySeed, cash: "1234.56" };
  expect(seedReady(seed, true)).toBe(true);
  expect(seedPayload(seed, true)).toMatchObject({ cash: "1234.56", credit: "0", debt: "0", stocks: [] });
});

it("全部转出、空仓等待、再次入金后延续收益净值，显示每期实际净入金", () => {
  const rows = performanceRows(
    [110, 0, 0, 200, 180].map((equity, i) => ({
      equity,
      day: String(i),
      basis: { net_flow: [50, -60, -60, 140, 140][i] },
    })),
    100,
    50,
  );
  expect(rows.map(r => r.periodFlow)).toEqual([0, -110, 0, 200, 0]);
  expect(rows.map(r => r.profit)).toEqual([10, 10, 10, 10, -10]);
  expect(rows[3].nav).toBeCloseTo(1.1);
  expect(rows[4].nav).toBeCloseTo(0.99);
  expect(rows[4].drawdown).toBeCloseTo(-0.1);
});

it("上期全额转出后按复投本金计算当日实际损益", () => {
  const rows = performanceRows([
    { day: "2026-01-05", equity: 0, basis: { net_flow: -100 } },
    { day: "2026-01-06", equity: 198, basis: { net_flow: 100 } },
  ], 100, 0);
  expect(rows[1].profit).toBe(-2);
  expect(rows[1].nav).toBeCloseTo(0.99);
});
