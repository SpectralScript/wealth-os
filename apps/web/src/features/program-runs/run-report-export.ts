import { readRunResult } from "@/lib/api/program-runs";
import { type SavedResult, factorResultContract } from "@/types/program-run";

export const strategyResultContract = "wealth-os.strategy-result/v1";

export const factorReportConventions = {
  date_interval: "start_inclusive_end_exclusive",
  group_returns: "forward_adjusted_gross_before_costs",
  group_return_unit: "return_fraction",
  icir: "unannualized",
};

export const strategyTargetUnits: Readonly<Partial<Record<string, "weight_fraction" | "asset_quantity">>> = {
  target_weights: "weight_fraction",
  target_quantities: "asset_quantity",
  buy: "asset_quantity",
  sell: "asset_quantity",
};

const strategyReportConventions = {
  time: "frozen_logical_and_effective_time",
  values: "as_reported_decimal_strings",
  target_units: strategyTargetUnits,
  signal_usage: "research_only",
};

export const runReportDefinitions = {
  "factor.evaluate": {
    resultContract: factorResultContract,
    exportName: "factor-evaluation",
    title: "固定因子报告",
    downloadLabel: "下载完整评估 JSON",
    conventions: {
      ...factorReportConventions,
      correlation_unit: "dimensionless",
      horizon_unit: "trading_session",
      sample_count_unit: "count",
    },
  },
  "strategy.run": {
    resultContract: strategyResultContract,
    exportName: "strategy-result",
    title: "固定策略报告",
    downloadLabel: "下载策略报告 JSON",
    conventions: strategyReportConventions,
  },
};

export type ReportOperation = keyof typeof runReportDefinitions;

export function reportOperation(operation: string): ReportOperation | undefined {
  return operation === "factor.evaluate" || operation === "strategy.run" ? operation : undefined;
}

type Reference = Partial<Record<"artifact_hash" | "manifest_hash" | "media_type", unknown>>;

export function sameResultReference(shown: Reference, current: Reference) {
  return typeof shown.artifact_hash === "string" && typeof shown.manifest_hash === "string"
    && shown.artifact_hash === current.artifact_hash && shown.manifest_hash === current.manifest_hash;
}

export function validateReportResult(
  operation: ReportOperation,
  expected: Reference | null | undefined,
  result: SavedResult,
) {
  const definition = runReportDefinitions[operation];
  if (result.contract !== definition.resultContract || result.result.contract !== definition.resultContract
    || result.reference.media_type !== "application/json") {
    throw new Error("报告需要已支持的 JSON 结果。请核对原运行的保存引用。");
  }
  if (!expected || !sameResultReference(expected, result.reference)) {
    throw new Error("制品引用已变化。请重新读取原运行。");
  }
  return result;
}

export async function loadRunReportExport(token: string, runId: string, operation: ReportOperation, shown: SavedResult) {
  const definition = runReportDefinitions[operation];
  validateReportResult(operation, shown.reference, shown);
  const current = validateReportResult(operation, shown.reference, await readRunResult(token, runId));
  return {
    filename: `${definition.exportName}-${runId}.json`,
    payload: {
      contract: `wealth-os.${definition.exportName}-export/v1`,
      run_id: runId,
      conventions: definition.conventions,
      saved_result: current,
    },
  };
}
