import { expect, it } from "vitest";

import { placePriceLabels } from "./market-price-labels";
import { keyPriceLines } from "./market-price-structure";

it("相邻价位按价格坐标从上到下单列排开，独立标签留在原位", () => {
  const labels = [{ anchor: 82, width: 73 }, { anchor: 125, width: 90 }, { anchor: 80, width: 88 }];
  const placed = placePriceLabels(labels, 290, 160);
  expect(placed.map(({ anchor }) => anchor)).toEqual([80, 82, 125]);
  expect(placed.map(({ center }) => center)).toEqual([70, 92, 125]);
  expect(placed.every(({ right }) => right === 285)).toBe(true);
});

it("上下贴边时标签留在主图中，折线仍能引用真实锚点", () => {
  const labels = [{ anchor: 2, width: 83 }, { anchor: 4, width: 94 }, { anchor: 109, width: 88 }];
  const placed = placePriceLabels(labels, 122, 110);
  expect(placed.map(({ anchor }) => anchor)).toEqual([2, 4, 109]);
  expect(placed.map(({ center }) => center)).toEqual([9, 31, 101]);
  expect(placed.every(({ left, right }) => left >= 19 && right === 117)).toBe(true);
});

it("仅合并完全相同的价位，合并后从最早的基准 K 线开始", () => {
  const high = { kind: "swing_high" as const, price: 100.002, known_on: "2026-02-10", origin_on: "2026-02-08" };
  const midpoint = { body: 100.003, full_range: 99, origin_on: "2026-02-10" };
  const lines = keyPriceLines({
    previous_high: high, previous_low: null, support: null, resistance: { ...high, origin_on: "2026-02-09" },
    midpoint, bullish_midpoint: null, events: [], bias: {},
  }, "selected", "body", 2);
  expect(lines.map(({ labels, price, originOn, value }) => ({ labels, price, originOn, value }))).toEqual([
    { labels: ["实体半分位"], price: 100.003, originOn: "2026-02-10", value: "100.003" },
    { labels: ["压力", "前高"], price: 100.002, originOn: "2026-02-08", value: "100.002" },
  ]);
});
