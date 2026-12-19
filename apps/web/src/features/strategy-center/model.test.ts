import { expect, it } from "vitest";
import { grouped, opinions, inWindow, type Center, type Signal } from "./model";

const buy: Signal = {
  symbol: "甲",
  mode: "live",
  account: "A",
  run: "one",
  code: "N4",
  source: "低位放量共振",
  scope: "组合甲",
  side: "买入",
  day: "2026-12-10",
  due: "2026-12-11",
  reason: "测试",
  href: "/",
};
const sell = { ...buy, scope: "组合乙", code: "N稳", side: "卖出" };

it("按证券归组，保留同源方案和同账户冲突，不净额抵销", () => {
  const [group] = grouped([
    buy,
    sell,
    { ...buy, mode: undefined, source: "周线稳涨回踩", side: "观察", due: undefined },
  ]);
  expect(group).toMatchObject({ sources: 2, sharedDay: true, conflict: true, status: "同范围冲突" });
  expect(group.items).toHaveLength(3);
});
it("暂停、过期、缺数和其他开盘窗口不参与当期意见比较", () => {
  for (const blocked of ["暂停", "已过期", "缺少数据"]) {
    expect(grouped([buy, { ...sell, blocked }])[0].status).toBe("待核对");
    expect(grouped([{ ...sell, blocked }])[0].status).toBe("不可用");
  }
  expect(grouped([buy, { ...sell, due: "2026-12-14" }])[0].conflict).toBe(false);
});

it("不同周期的观察与已失效信号均不能形成同日多源", () => {
  const week = { ...buy, mode: undefined, source: "周线稳涨回踩", side: "观察", due: undefined };
  expect(grouped([week, buy])[0].sharedDay).toBe(true);
  expect(grouped([week, { ...buy, day: "2026-12-09" }])[0].sharedDay).toBe(false);
  expect(grouped([week, { ...buy, blocked: "暂停" }])[0].sharedDay).toBe(false);
});

it("实盘退出排在其他买入前，跨范围差异单列", () => {
  const other = { ...buy, symbol: "乙", account: "C" };
  const [first] = grouped([other, { ...buy, account: "B" }, { ...sell, mode: "live" }]);
  expect(first).toMatchObject({ symbol: "甲", status: "实盘退出", conflict: false, divergence: true });
});

it("筛选单个来源仍提示同账户冲突，跨账户、未知账户不算冲突", () => {
  expect(grouped([buy, sell], (r) => r === buy)[0]).toMatchObject({ conflict: true, hidden: 1 });
  expect(grouped([buy, { ...sell, account: "B" }])[0]).toMatchObject({ conflict: false, divergence: true });
  expect(grouped([buy, { ...sell, account: undefined }])[0].conflict).toBe(false);
});

it("按北京时间处理研究日期、来源重复和开盘过期边界", () => {
  const order = { ...buy, symbol: "600000.SS", qty: 1 };
  const data = {
    as_of: "2026-12-11T01:24:59Z",
    portfolios: [],
    research: [{ id: "r", observed: "2026-12-09T16:02:00Z", symbol: "600000.SH" }],
    runs: [{ id: "a", strategy: "N4", account_id: "A", mode: "live", signals: [order, order] }],
  } as unknown as Center;
  const rows = opinions(data);
  expect(rows).toHaveLength(2);
  expect(rows[0].day).toBe("2026-12-10");
  expect(inWindow(rows[0], data.as_of)).toBe(false);
  expect(rows[1].symbol).toBe("600000.SH");
  expect(rows[1].blocked).toBeUndefined();
  expect(opinions({ ...data, as_of: "2026-12-11T01:25:00Z" })[1].blocked).toBe("已过期");
});
