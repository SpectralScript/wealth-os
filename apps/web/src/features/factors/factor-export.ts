import { fetchComparison, type ComparisonSave, type FactorComparison } from "@/lib/api/factor-comparisons";
import { factorReportConventions, sameResultReference } from "@/features/program-runs/run-report-export";

export type ComparisonMetricFilter = Pick<ComparisonSave, "metric_group" | "available_only">;
type MetricGroup = Exclude<ComparisonMetricFilter["metric_group"], "all">;
type MetricKey = keyof NonNullable<FactorComparison["left_metrics"]>;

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

export function comparisonRows(comparison: FactorComparison, filter: ComparisonMetricFilter) {
  const { left_metrics: left, right_metrics: right } = comparison;
  if (!left || !right || comparison.differences.length) return [];
  return metrics.filter(({ key, group }) => (
    (filter.metric_group === "all" || group === filter.metric_group)
    && (!filter.available_only || (left[key] !== null && right[key] !== null))
  )).map(({ key, label, unit }) => ({ key, label, unit, left: left[key], right: right[key] }));
}

export async function loadComparisonExport(token: string, shown: FactorComparison, filter: ComparisonMetricFilter) {
  const { metric_group, available_only } = filter;
  const current = await fetchComparison(token, shown.left.run_id, shown.right.run_id);
  if (current.left.run_id !== shown.left.run_id || current.right.run_id !== shown.right.run_id
    || !sameResultReference(shown.left, current.left) || !sameResultReference(shown.right, current.right)) {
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
      conventions: factorReportConventions,
      left: current.left,
      right: current.right,
      filter: selection,
      metrics: rows,
    },
  };
}
