import { describe, expect, it } from "vitest";

import {
  currentChinaMonthRange,
  formatChinaDateTime,
  nowChinaIsoString,
  todayChinaIsoDate,
} from "./time";

describe("中国时区时间工具", () => {
  it("按 Asia/Shanghai 展示接口时间", () => {
    expect(formatChinaDateTime("2026-05-22T12:00:00Z")).toBe("2026/5/22 20:00:00");
  });

  it("按 Asia/Shanghai 计算日期", () => {
    expect(todayChinaIsoDate(new Date("2026-05-21T16:30:00Z"))).toBe("2026-05-22");
  });

  it("按 Asia/Shanghai 计算当前月份范围", () => {
    expect(currentChinaMonthRange(new Date("2026-04-30T16:30:00Z"))).toEqual({
      start: "2026-05-01",
      end: "2026-05-31",
    });
  });

  it("生成带中国时区偏移的 ISO 时间", () => {
    expect(nowChinaIsoString(new Date("2026-05-22T12:00:00Z"))).toBe("2026-05-22T20:00:00+08:00");
  });
});
