import { fetchComparison, type ComparisonSave, type FactorComparison } from "@/lib/api/factor-comparisons";
import { readRunResult } from "@/lib/api/program-runs";
import { type SavedResult, factorResultContract } from "@/types/program-run";

export type ComparisonMetricFilter = Pick<ComparisonSave, "metric_group" | "available_only">;
type MetricGroup = Exclude<ComparisonMetricFilter["metric_group"], "all">;
type MetricKey = keyof NonNullable<FactorComparison["left_metrics"]>;
type Reference = Partial<Record<"artifact_hash" | "manifest_hash", unknown>>;

const metrics: { key: MetricKey; label: string; group: MetricGroup; unit: "ratio" | "count" | "return_fraction" }[] = [
  { key: "ic", label: "IC", group: "predictive", unit: "ratio" },
  { key: "rank_ic", label: "Rank IC", group: "predictive", unit: "ratio" },
  { key: "icir", label: "ICIR", group: "predictive", unit: "ratio" },
  { key: "rank_icir", label: "Rank ICIR", group: "predictive", unit: "ratio" },
  { key: "ic_section_count", label: "有效 IC 截面", group: "predictive", unit: "count" },
  { key: "paired_count", label: "有效配对数", group: "predictive", unit: "count" },
  { key: "long_short_return", label: "平均多空毛收益", group: "returns", unit: "return_fraction" },
  { key: "monotonicity", label: "分组单调性", group: "returns", unit: "ratio" },
  { key: "group_section_count", label: "完整分组截面", group: "returns", unit: "count" },
  { key: "monotonicity_section_count", label: "单调性截面", group: "returns", unit: "count" },
];

const conventions = {
  date_interval: "start_inclusive_end_exclusive",
  group_returns: "forward_adjusted_gross_before_costs",
  group_return_unit: "return_fraction",
  icir: "unannualized",
};

export function comparisonRows(comparison: FactorComparison, filter: ComparisonMetricFilter) {
  const { left_metrics: left, right_metrics: right } = comparison;
  if (!left || !right || comparison.differences.length) return [];
  return metrics.filter(({ key, group }) => (
    (filter.metric_group === "all" || group === filter.metric_group)
    && (!filter.available_only || (left[key] !== null && right[key] !== null))
  )).map(({ key, label, unit }) => ({ key, label, unit, left: left[key], right: right[key] }));
}

function sameReference(shown: Reference, current: Reference) {
  return typeof shown.artifact_hash === "string" && typeof shown.manifest_hash === "string"
    && shown.artifact_hash === current.artifact_hash && shown.manifest_hash === current.manifest_hash;
}

export async function loadEvaluationExport(token: string, runId: string, shown: SavedResult) {
  const current = await readRunResult(token, runId);
  if (shown.contract !== factorResultContract || current.contract !== factorResultContract) {
    throw new Error("固定因子结果契约不匹配。请重新读取原运行。");
  }
  if (!sameReference(shown.reference, current.reference)) {
    throw new Error("制品引用已变化。请重新读取评估结果后再下载。");
  }
  return {
    filename: `factor-evaluation-${runId}.json`,
    payload: {
      contract: "wealth-os.factor-evaluation-export/v1",
      run_id: runId,
      conventions,
      saved_result: current,
    },
  };
}

export async function loadComparisonExport(token: string, shown: FactorComparison, filter: ComparisonMetricFilter) {
  const { metric_group, available_only } = filter;
  const current = await fetchComparison(token, shown.left.run_id, shown.right.run_id);
  if (current.left.run_id !== shown.left.run_id || current.right.run_id !== shown.right.run_id
    || !sameReference(shown.left, current.left) || !sameReference(shown.right, current.right)) {
    throw new Error("制品引用已变化。请重新比较后再下载。");
  }
  if (current.differences.length || !current.left_metrics || !current.right_metrics) {
    throw new Error("当前两条评估不可比。请重新选择固定评估。");
  }
  const selection = { metric_group, available_only };
  const rows = comparisonRows(current, selection);
  if (!rows.length) throw new Error("当前筛选下没有可下载的指标。");
  return {
    filename: `factor-comparison-${current.left.run_id}-${current.right.run_id}.json`,
    payload: {
      contract: "wealth-os.factor-comparison-export/v1",
      conventions,
      left: current.left,
      right: current.right,
      filter: selection,
      metrics: rows,
    },
  };
}
