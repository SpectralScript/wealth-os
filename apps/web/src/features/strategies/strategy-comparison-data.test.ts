import { expect, it } from "vitest";

import { compareHistory } from "./strategy-comparison-data";

it("跨标的按共同日期对齐，保留真实零值、缺口和行业变化断点", () => {
  const points = [
    { date: "2026-11-23", detail: "电子", values: { rm20: 0 } },
    { date: "2026-11-25", detail: "电子", values: { rm20: 0.6 } },
    { date: "2026-11-26", detail: "通信", values: { rm20: 1.2 } },
    { date: "2026-11-27", detail: "通信", values: { rm20: null } },
  ];
  const result = compareHistory(points,
    ["2026-11-23", "2026-11-24", "2026-11-25", "2026-11-26", "2026-11-27"], "rm20", true);
  expect(result.line).toEqual([
    ["2026-11-23", 0], ["2026-11-24", null], ["2026-11-25", 0.6],
    ["2026-11-26", null], ["2026-11-26", 1.2], ["2026-11-27", null],
  ]);
  expect(result.count).toBe(3);
  expect(result.latest).toBe(points[2]);
});

it("同日披露的不同报告期保留各自的观测，缺值不进入散点图", () => {
  const result = compareHistory([
    { date: "2026-04-24", detail: "2025-12-31", values: { sue: 1.25 } },
    { date: "2026-04-24", detail: "2026-03-31", values: { sue: -0.8 } },
    { date: "2026-08-14", detail: "2026-06-30", values: { sue: null } },
  ], undefined, "sue", false);
  expect(result.line).toEqual([["2026-04-24", 1.25], ["2026-04-24", -0.8]]);
  expect(result.latest?.detail).toBe("2026-03-31");
});
