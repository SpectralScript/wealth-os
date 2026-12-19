import { expect, it } from "vitest";
import { executionGaps, liveTrades } from "./live-trades";
import type { Run, Signal } from "./model";

it("分笔成交对照调整后的唯一同向计划，跳过、跨账户或存在歧义时不匹配", () => {
  const entry = { symbol: "600000.SS", side: "买入", qty: 100, price: 9, fee: 5 };
  const signal = { ...entry, symbol: "600000.SH", due: "2026-12-11", day: "2026-12-10", limit: 10, qty: 400 };
  const day = { day: signal.day, account_id: "a", signals: [signal], execution: [{ ...signal, qty: 200 }] };
  const trades = [entry, entry, { ...entry, side: "卖出" }];
  const read = (days: unknown[]) =>
    liveTrades({
      active: true,
      account_id: "a",
      actual: { trades_by_day: { [signal.due]: trades } },
      days,
    } as Run);
  expect(read([day]).map((t) => [t.qty, t.planned])).toEqual([
    [100, 200],
    [100, 200],
    [100, undefined],
  ]);
  const revised = { ...day, issued: day.execution, recalculated: true };
  expect(read([revised]).map(t => [t.qty, t.planned])).toEqual([
    [100, 400],
    [100, 400],
    [100, undefined],
  ]);
  expect(read([{ ...revised, signals: [] }])[0].planned).toBeUndefined();
  expect(read([{ ...day, execution: [] }])[0].planned).toBeUndefined();
  expect(read([{ ...day, account_id: "b" }])[0].planned).toBeUndefined();
  expect(read([day, day])[0].planned).toBeUndefined();
});

it("同股买入按实际资金来源关联各自的委托，普通卖出和卖券还款共用卖出计划", () => {
  const day = "2026-12-11";
  const signal = { symbol: "600000.SH", due: day, day: "2026-12-10", qty: 500 };
  const parts: Signal["parts"] = [{ funding: "现金买入", qty: 300 }, { funding: "融资买入", qty: 200 }];
  const entry = { symbol: "600000", qty: 100, price: 9, fee: 5 };
  const trades = ["买入", "卖出"].flatMap(side =>
    ["0", "900"].map(financing_amount => ({ ...entry, side, financing_amount })),
  );
  const signals: Signal[] = [
    { ...signal, side: "买入", funding: "分笔买入", parts, name: "浦发银行", industry: "银行", close: 9, limit: 10, reason: "建仓" },
    { ...signal, side: "卖出", name: "浦发银行", industry: "银行", close: 9, limit: null, reason: "清仓" },
  ];
  const run: Partial<Run> = {
    active: false,
    account_id: "a",
    archived_trades: { [day]: trades },
    days: [{ day: signal.day, account_id: "a", signals } as Run["days"][number]],
  };
  const result = liveTrades(run as Run);
  expect(result.map(t => [t.funding ?? t.side, t.planned])).toEqual([
    ["现金买入", 300], ["融资买入", 200], ["卖出", 500], ["卖出", 500],
  ]);
});

it("未收到回报时不推断漏买，确认未成交后只核对本策略的重算计划", () => {
  const due = "2026-12-11";
  const plan: Signal = { day: "2026-12-10", due, side: "买入", symbol: "600000.SH",
    name: "浦发银行", industry: "银行", qty: 200, limit: 10, close: 9, reason: "测试" };
  const row = { day: plan.day, account_id: "a", strategy: "N4", signals: [plan],
    issued: [{ ...plan, qty: 500 }], execution: [{ ...plan, qty: 400 }] } as Run["days"][number];
  const run: Partial<Run> = {
    active: true, strategy: "N4", account_id: "a",
    days: [row, { ...row, strategy: "F中", signals: [{ ...plan, qty: 300 }] }],
    actual: { account: "测试", portfolio: "p", balance: 10000, cash: 10000, positions: [], trades_by_day: {} },
  };
  expect(executionGaps(run as Run).size).toBe(0);
  const confirmed = { ...run, actual: { ...run.actual, report_days: [due] } } as Run;
  expect(executionGaps(confirmed).get(due)).toMatchObject([{ qty: 0, diff: -200 }]);
});
