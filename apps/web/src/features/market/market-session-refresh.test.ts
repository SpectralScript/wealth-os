import { describe, expect, it } from "vitest";

import { chartHeadRefreshAt, marketRefreshDelay, observeMarketSession } from "./market-session-refresh";

const openAt = "2026-06-02T09:30:00+08:00";
const pauseAt = "2026-06-02T11:30:00+08:00";
const resumeAt = "2026-06-02T13:00:00+08:00";
const closeAt = "2026-06-02T15:00:00+08:00";

describe("行情图交易时段刷新", () => {
  it("使用下一交易边界补足行情刷新时点，并跳过已经同步过的边界", () => {
    const open = Date.parse(openAt);
    const before = observeMarketSession(undefined, false, openAt, open - 60000);
    expect(chartHeadRefreshAt(null, before, open - 60000)).toBe(open);
    const live = observeMarketSession(before, true, pauseAt, open + 2000);
    expect(chartHeadRefreshAt(null, live, open - 1000)).toBe(open);
    expect(chartHeadRefreshAt(null, live, open + 1000)).toBe(Date.parse(pauseAt));
    expect(chartHeadRefreshAt("2026-06-02T09:31:00+08:00", live, open + 1000)).toBe(open + 60000);
    expect(chartHeadRefreshAt("2026-06-02T11:30:00+08:00", before, open + 1000)).toBe(Date.parse(pauseAt));
  });

  it("恢复前台时识别跨过的两段交易窗口，即使交易状态布尔值相同", () => {
    const morning = observeMarketSession(undefined, true, pauseAt, Date.parse(openAt));
    const afternoon = observeMarketSession(morning, true, closeAt, Date.parse(resumeAt) + 1000);
    expect(afternoon.changedAt).toBe(Date.parse(pauseAt));
    expect(chartHeadRefreshAt(null, afternoon, Date.parse(openAt))).toBe(Date.parse(pauseAt));
    expect(chartHeadRefreshAt(null, afternoon, Date.parse(resumeAt))).toBe(Date.parse(closeAt));
  });

  it("已到边界时尽快重查，失败时退避，并限制浏览器定时器最大间隔", () => {
    const now = Date.parse(closeAt);
    expect(marketRefreshDelay(now - 2000, false, now)).toBe(1000);
    expect(marketRefreshDelay(now - 2000, true, now)).toBe(60000);
    expect(marketRefreshDelay(now + 4_000_000_000, false, now)).toBeLessThan(2 ** 31);
  });
});
