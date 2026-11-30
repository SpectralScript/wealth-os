import { expect, it, vi } from "vitest";

import { getJson } from "@/lib/api/core";

import { readMetricHistoryRange } from "./metric-history-query";

vi.mock("@/lib/api/core", () => ({ getJson: vi.fn() }));

const subject = { scope: "residual", symbol: "600000.SH", name: "浦发银行", kind: "stock", instrumentId: "security-1" } as const;
const signal = new AbortController().signal;
const range = { start: "2026-11-02", end: "2026-11-27" };

it("按互斥日期游标补齐区间，同时传递证券身份和取消信号", async () => {
  vi.mocked(getJson).mockReset();
  vi.mocked(getJson).mockResolvedValueOnce({
    status: "ok", next_before: "2026-11-16",
    points: [{ date: "2026-11-27", values: { rm20: 0 } }],
  }).mockResolvedValueOnce({
    status: "partial", next_before: "2026-10-20",
    points: [{ date: "2026-10-28", values: { rm20: 1 } }, { date: "2026-11-05", values: { rm20: null } }],
  });
  const result = await readMetricHistoryRange("token", subject, range, signal);
  expect(vi.mocked(getJson).mock.calls).toEqual([
    ["/api/v1/market-monitor/strategy-history/residual/600000.SH?before=2026-11-28&kind=stock&instrument_id=security-1", "token", signal],
    ["/api/v1/market-monitor/strategy-history/residual/600000.SH?before=2026-11-16&kind=stock&instrument_id=security-1", "token", signal],
  ]);
  expect(result.points.map((point) => point.values.rm20)).toEqual([null, 0]);
  expect(result.statuses).toEqual(["ok", "partial"]);
  expect(result.interrupted).toBe(false);
  expect(result.hasEarlier).toBe(true);
});

it("接口末页跨越当前区间时仍可继续读取较早的日期", async () => {
  vi.mocked(getJson).mockReset();
  const points = [{ date: "2026-10-28", values: { rm20: 1 } }, { date: "2026-11-05", values: { rm20: 0.2 } }];
  vi.mocked(getJson).mockResolvedValue({ status: "ok", next_before: null, points });
  const recent = await readMetricHistoryRange("token", subject, range, signal);
  expect(recent.points).toEqual(points.slice(1));
  expect(recent.hasEarlier).toBe(true);
  const earlier = await readMetricHistoryRange("token", subject, { start: "2026-10-01", end: "2026-11-01" }, signal);
  expect(earlier.points).toEqual(points.slice(0, 1));
  expect(earlier.hasEarlier).toBe(false);
});

it("较早的历史页读取失败时保留已取得的观测并标记中断", async () => {
  vi.mocked(getJson).mockReset();
  vi.mocked(getJson).mockResolvedValueOnce({
    status: "ok", next_before: "2026-11-16",
    points: [{ date: "2026-11-27", values: { rm20: 0.3 } }],
  }).mockRejectedValueOnce(new Error("历史读取中断"));
  const result = await readMetricHistoryRange("token", subject, range, signal);
  expect(result.points).toHaveLength(1);
  expect(result.interrupted).toBe(true);
});
