import { it, expect } from "vitest";
import { eventHistory, eventLink, weeklyCode } from "./context";
import { marksFor } from "./journal";
import { compareArchive } from "../market/event-tracking";
import { forecastUseful } from "../market/market-uptrend-evaluation";
const event = {
  code: weeklyCode,
  symbol: "600000.SH",
  day: "2026-12-11",
  batch: "2026-12-11T18:00:00+08:00",
  stage: "回踩观察",
};

it("同日新批次重新提示，个人标记不跨证券", () => {
  const marks = [{ ...event, action: "follow" as const, at: event.batch }];
  expect(marksFor(marks, event)).toMatchObject({ pending: false, following: true });
  expect(marksFor(marks, { ...event, batch: "新批次" }).pending).toBe(true);
  expect(marksFor(marks, { ...event, symbol: "600001.SH" }).following).toBe(false);
  expect(marksFor(marks, { ...event, day: "2026-12-14", stage: "反弹确认" }).status).toBe("阶段变化");
  expect(
    new URL(eventLink(event.symbol, event.day, event.code, event.batch), "https://localhost").searchParams.get(
      "batch",
    ),
  ).toBe(event.batch);
});
it("跨版本或不完整归档不推断连续命中", () => {
  const before = {
    status: "ready",
    trade_date: "2026-12-10",
    rule_version: 3,
    total: 1,
    rules: [{ code: weeklyCode }],
    items: [{ ...event, weekly_pullback: { stage: "confirmed" } }],
  } as unknown as Parameters<typeof compareArchive>[1];
  const now = { ...before, trade_date: event.day };
  expect(compareArchive(event, now, before)).toBe("反弹确认 → 回踩观察");
  for (const changed of [{ rule_version: 2 }, { status: "partial" as const }, { items: undefined }, { total: 9 }])
    expect(compareArchive(event, now, { ...before, ...changed })).toContain("暂不比较");
});
it("样本不足或前推误差未同时改善时降级估计", () => {
  const check = {
    horizon: 10,
    observed: 30,
    signal_days: 10,
    brier: 0.2,
    baseline_brier: 0.3,
    return_mae: 0.01,
    baseline_return_mae: 0.02,
  };
  expect(forecastUseful(check)).toBe(true);
  expect(forecastUseful({ ...check, observed: 29 })).toBe(false);
  expect(forecastUseful({ ...check, signal_days: 9 })).toBe(false);
  expect(forecastUseful({ ...check, brier: 0.3 })).toBe(false);
  expect(forecastUseful({ ...check, return_mae: 0.05 })).toBe(false);
});

it("归档版本变化后不延用旧阶段，单次忽略不取消跨日跟踪", () => {
  const marks = [
    { ...event, version: 3, action: "mute" as const, at: event.batch },
    { ...event, day: "2026-12-10", version: 3, action: "follow" as const, at: event.batch },
  ];
  expect(marksFor(marks, { ...event, version: 3 }).pending).toBe(false);
  expect(marksFor(marks, { ...event, day: "2026-12-14", version: 4 })).toMatchObject({
    pending: true,
    following: true,
    status: "未读",
  });
});

it("事件日回看排除未来行情并拒绝串标的、跨复权或延迟行情", () => {
  const data = {
    kind: "stock",
    symbol: event.symbol,
    status: "ok",
    adjustment: "raw",
    rows: [{ trade_date: "2026-12-14" }, { trade_date: event.day }, { trade_date: "2026-12-10" }],
  } as unknown as Parameters<typeof eventHistory>[0];
  expect(eventHistory(data, event.symbol, event.day).map((r) => r.trade_date)).toEqual(["2026-12-10", event.day]);
  for (const change of [{ symbol: "000001.SZ" }, { adjustment: "adjusted" }, { status: "delayed" }])
    expect(() => eventHistory({ ...data, ...change } as typeof data, event.symbol, event.day)).toThrow();
});
