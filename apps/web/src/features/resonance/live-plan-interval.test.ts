import { expect, it } from "vitest";

import { livePlanInterval } from "./model";

it("实盘工作日盘前每五秒读取核验结果，按北京时间截止", () => {
  expect(livePlanInterval(Date.parse("2026-12-18T00:39:59Z"))).toBe(60000);
  expect(livePlanInterval(Date.parse("2026-12-18T00:40:00Z"))).toBe(5000);
  expect(livePlanInterval(Date.parse("2026-12-18T01:24:59Z"))).toBe(5000);
  expect(livePlanInterval(Date.parse("2026-12-18T01:25:00Z"))).toBe(60000);
  expect(livePlanInterval(Date.parse("2026-12-19T01:00:00Z"))).toBe(60000);
});
