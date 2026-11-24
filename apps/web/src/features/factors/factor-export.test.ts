import { beforeEach, expect, it, vi } from "vitest";

import { fetchComparison, type FactorComparison } from "@/lib/api/factor-comparisons";
import { readRunResult } from "@/lib/api/program-runs";
import { type SavedResult, factorResultContract } from "@/types/program-run";

import { comparisonRows, loadComparisonExport, loadEvaluationExport } from "./factor-export";

vi.mock("@/lib/api/factor-comparisons", () => ({ fetchComparison: vi.fn() }));
vi.mock("@/lib/api/program-runs", () => ({ readRunResult: vi.fn() }));

const evaluation: SavedResult = {
  reference: { artifact_hash: "sha256:artifact", manifest_hash: "sha256:manifest" },
  contract: factorResultContract,
  result: {
    input: { dataset_id: "fixed-dataset", parameters: { horizon: 5, direction: 1, groups: 2 } },
    summary: { icir: null, rank_icir: 0, long_short_return: 0.0000001 },
    ic_series: [{ cross_section: "2026-09-01", ic: 0 }],
    group_series: [{ cross_section: "2026-09-01", returns_by_group: { "1": -0.01, "2": 0 } }],
    excluded_sections: { "2026-09-02": "因子值恒定" },
  },
};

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

it("完整评估在下载时重新授权，并保留原制品的冻结口径、零、空值和收益小数", async () => {
  vi.mocked(readRunResult).mockResolvedValue(evaluation);
  const downloaded = await loadEvaluationExport("token", "run", evaluation);
  expect(readRunResult).toHaveBeenCalledWith("token", "run");
  expect(downloaded.filename).toBe("factor-evaluation-run.json");
  expect(downloaded.payload.saved_result).toEqual(evaluation);
  expect(downloaded.payload.conventions.group_return_unit).toBe("return_fraction");
  vi.mocked(readRunResult).mockRejectedValueOnce(new Error("来源授权已失效"));
  await expect(loadEvaluationExport("token", "run", evaluation)).rejects.toThrow("来源授权已失效");
  vi.mocked(readRunResult).mockResolvedValueOnce({ ...evaluation, reference: { ...evaluation.reference, manifest_hash: "changed" } });
  await expect(loadEvaluationExport("token", "run", evaluation)).rejects.toThrow("制品引用已变化");
});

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
