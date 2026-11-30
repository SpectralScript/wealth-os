import { expect, it } from "vitest";

import { loadedIndicatorRange } from "./indicator-timeline";

const latest = { start: "2026-08-29", end: "2026-11-29" };
const older = [{ start: "2026-05-28", end: "2026-08-28" }, { start: "2026-02-27", end: "2026-05-27" }];

it("多条序列的同一历史窗口读取结束前保持原时间轴", () => {
  expect(loadedIndicatorRange(latest, older, [
    { settledWindows: 3, loadedWindows: 3 }, { settledWindows: 2, loadedWindows: 2 },
  ])).toEqual({ start: older[0].start, end: latest.end });
});

it("其他序列读取失败时仍可浏览已完成的历史数据", () => {
  expect(loadedIndicatorRange(latest, older, [
    { settledWindows: 3, loadedWindows: 3 }, { settledWindows: 3, loadedWindows: 2 },
  ])).toEqual({ start: older[1].start, end: latest.end });
});

it("最新一批补页全部失败时保留已完成的窗口", () => {
  expect(loadedIndicatorRange(latest, older, [
    { settledWindows: 3, loadedWindows: 2 }, { settledWindows: 3, loadedWindows: 1 },
  ])).toEqual({ start: older[0].start, end: latest.end });
});
