import { beforeEach, expect, it, vi } from "vitest";

import { fetchComparison, type FactorComparison } from "@/lib/api/factor-comparisons";

import { comparisonRows, loadComparisonExport } from "./factor-export";

vi.mock("@/lib/api/factor-comparisons", () => ({ fetchComparison: vi.fn() }));
function comparable(): FactorComparison {
  const left = {
    run_id: "left-run", factor: "book_to_price", feature_definition_hash: "left-definition",
    dataset_id: "dataset", snapshot_id: "snapshot", symbols: ["000001.SZ", "600000.SH"],
    start: "2026-09-01", end: "2026-09-03", horizon: 1, direction: 1 as const,
    groups: 2, label: "forward_adjusted_return_1d", history_mode: "current_restated",
    artifact_hash: "left-artifact", manifest_hash: "left-manifest",
  };
  const metrics = {
    ic: 0, rank_ic: 1, icir: null, rank_icir: 0, ic_section_count: 2, paired_count: 4,
    long_short_return: 0, monotonicity: 0, group_section_count: 2, monotonicity_section_count: 2,
  };
  return {
    left, right: { ...left, run_id: "right-run", factor: "total_return_1d", artifact_hash: "right-artifact", manifest_hash: "right-manifest" },
    differences: [], left_metrics: metrics, right_metrics: { ...metrics, long_short_return: 0.01 },
    saved_view: null, saved_view_stale: false,
  };
}

beforeEach(() => vi.resetAllMocks());

it("比较下载复用可见指标规则和当前筛选，并核对两份制品身份", async () => {
  const current = comparable();
  vi.mocked(fetchComparison).mockResolvedValue(current);
  const filter = { metric_group: "predictive", available_only: false } as const;
  const downloaded = await loadComparisonExport("token", current, filter);
  expect(fetchComparison).toHaveBeenCalledWith("token", "left-run", "right-run");
  expect(downloaded.payload).toMatchObject({ left: current.left, right: current.right, filter });
  expect(downloaded.payload.metrics).toEqual(comparisonRows(current, filter));
  expect(downloaded.payload.metrics).toContainEqual({ key: "icir", label: "ICIR", unit: "ratio", left: null, right: null });
  expect(comparisonRows(current, { ...filter, available_only: true })).toContainEqual({ key: "ic", label: "IC", unit: "ratio", left: 0, right: 0 });
  expect(comparisonRows(current, { ...filter, available_only: true }).some(row => row.key === "icir")).toBe(false);
  vi.mocked(fetchComparison).mockResolvedValueOnce({ ...current, differences: ["收益周期"] });
  await expect(loadComparisonExport("token", current, filter)).rejects.toThrow("当前两条评估不可比");
  vi.mocked(fetchComparison).mockResolvedValueOnce({ ...current, right: { ...current.right, manifest_hash: "changed" } });
  await expect(loadComparisonExport("token", current, filter)).rejects.toThrow("制品引用已变化");
});
