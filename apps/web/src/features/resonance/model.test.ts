import { strategySearchTerms } from "./strategy-label";
import { expect, it } from "vitest";
import { benchmarkLabel, dividendCodes, financingPercent, compare, type Summary } from "./model";

function sample(capital: number, series: Summary["series"]): Summary {
  return {
    id: "1",
    active: true,
    created: "2026-12-01",
    mode: "history",
    account_id: null,
    strategy: "N4",
    count: 0,
    capital,
    series,
  };
}
it("共同区间从前一日权益计算，保留首日损益，截断更晚日期", () => {
  const a = sample(100000, [
    ["01", 120000, false],
    ["02", 108000, false],
    ["03", 129600, true],
    ["04", 110000, false],
  ]);
  const b = sample(200000, [
    ["02", 180000, false],
    ["03", 216000, false],
  ]);
  const [first, second] = compare([a, b], true);
  expect(first.points).toEqual(second.points);
  expect(first.drawdown).toBeCloseTo(0.1);
  expect(first.gain).toBeCloseTo(0.08);
  expect(first.profit).toBe(9600);
  expect(first.sharpe).toBeCloseTo((0.05 * Math.sqrt(252)) / Math.sqrt(0.045));
  expect(first.replayed).toBe(1);
  expect(compare([a, b], false)[0].drawdown).toBeCloseTo(1 - 110000 / 129600);
});
it("无波动、首日和未启动的共同区间不产生虚构夏普", () => {
  const a = sample(100000, [
    ["01", 100000, false],
    ["02", 100000, false],
  ]);
  expect(compare([a], false)[0].sharpe).toBeNull();
  expect(compare([a, sample(50000, [])], true)[0].points).toEqual([]);
  expect(compare([sample(100000, [["01", 90000, false]])], false)[0].sharpe).toBeNull();
});

it("回撤走势随新高归零，最大跌幅与区间回撤一致", () => {
  const [row] = compare(
    [
      sample(100000, [
        ["01", 90000, false],
        ["02", 120000, false],
        ["03", 90000, true],
      ]),
    ],
    false,
  );
  expect(row.underwater[0][1]).toBeCloseTo(-0.1);
  expect(row.underwater[1][1]).toBe(0);
  expect(row.underwater[2][1]).toBe(-row.drawdown);
  expect(row.drawdown).toBe(0.25);
});

it("自选净值区间沿用前收盘权益，年化收益使用实际天数", () => {
  const run = sample(100000, [
    ["2026-01-02", 150000, false],
    ["2026-01-05", 135000, false],
    ["2026-02-05", 165000, false],
  ]);
  const [r] = compare([run], false, { start: "2026-01-03", end: "2026-02-05" });
  expect(r.points[0]).toEqual(["2026-01-05", 0.9]);
  expect(r.gain).toBeCloseTo(0.1);
  expect(r.profit).toBe(15000);
  expect(r.annual).toBeCloseTo(1.1 ** (365.25 / 32) - 1);
  expect(r.drawdown).toBeCloseTo(0.1);
});

it("长青红利三个现金基准与两个内置融资基准", () => {
  expect(dividendCodes).toEqual(["DIV-P16-M","DIV-P12-M","DIV-G4-C","DIV-G4-HF","DIV-G4-J40"]);
  expect(financingPercent("DIV-G4-J40")).toBe(100);
  expect(financingPercent("DIV-G4-HF")).toBe(100);
  for (const base of ["DIV-P08", "DIV-P12", "DIV-P16"]) {
    expect(financingPercent(base + "-M")).toBe(0);
    for (const rate of [30, 50]) {
      const code = base + "-F" + rate;
      expect(financingPercent(code)).toBe(0);
      expect(benchmarkLabel(code)).toBe(code);
    }
  }
  expect(financingPercent("DIV-P12-F90")).toBe(0);
});

it.each(["DDR-M", "DDR-F-R1", "DDR-Half", "DDR-Cap6-R1"])("%s 年化与历史账户同按交易日复合", (strategy) => {
  const run = sample(100, [
    ["2026-12-11", 100, true],
    ["2026-12-14", 101, true],
  ]);
  const [metrics] = compare([{ ...run, strategy }], false);
  expect(metrics.annual).toBeCloseTo(1.01 ** 126 - 1, 10);
  expect(metrics.sharpe).toBeCloseTo(Math.sqrt(126), 10);
  const [single] = compare([{ ...run, strategy, series: run.series.slice(0, 1) }], false);
  expect(single.annual).toBe(0);
  expect(single.sharpe).toBeNull();
});

it("长青红利按空仓起点之后的交易日计算年化", () => {
  const run = { ...sample(100000, [["2026-01-02", 100000, true], ["2026-01-05", 100100, true]]), strategy:"DIV-G4-C" };
  expect(compare([run], false)[0].annual).toBeCloseTo(1.001 ** 252 - 1);
  expect(compare([{...run,series:run.series.slice(0,1)}],false)[0].annual).toBeNull();
});

it("历史快照名称按原策略键更新，未登记版本保留原名", () => {
  expect(benchmarkLabel("DIV-G4-C", "长青红利 · 增强")).toBe("DIV-G4-C · 红利股债配置 · 五股核心复选");
  expect(benchmarkLabel("OLD", "归档方案")).toBe("OLD · 归档方案");
});

it("搜索保留旧称、原键和内部代码", () => {
  expect(strategySearchTerms("DIV-G4-C")).toContain("长青红利 · 增强");
  expect(strategySearchTerms("DIV-G4-C")).toContain("五股核心复选");
  expect(strategySearchTerms("N稳")).not.toContain("RES-C1");
  expect(strategySearchTerms("N稳")).toContain("N稳");
});
