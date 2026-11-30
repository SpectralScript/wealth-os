import { expect, it } from "vitest";

import { initialIndicatorRange, olderIndicatorRange } from "./indicator-timeline";

it("自然月边界按月末处理，预读与当前区间相邻且不重叠", () => {
  expect(initialIndicatorRange("2024-05-31")).toEqual({ start: "2024-02-29", end: "2024-05-31" });
  expect(olderIndicatorRange("2024-02-29", "2024-01-15")).toEqual({ start: "2024-01-15", end: "2024-02-28" });
  expect(olderIndicatorRange("2024-01-15", "2024-01-15")).toBeNull();
});
