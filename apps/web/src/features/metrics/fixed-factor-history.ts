import { ApiClientError } from "@/lib/api/core";
import { DataPlatformClient } from "@/lib/api/data-platform";
import { todayChinaIsoDate } from "@/lib/time";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import type { ChartDateRange } from "./chart-date-range";
import { shiftHistoryDate } from "./metric-history-query";
import type { FixedFactorHistory, HistoryPoint, HistoryUnit, MetricSeries } from "./metric-series";

const names: Record<string, string> = {
  sma_20d: "20 日简单移动平均 SMA20", rsi_20d: "20 日相对强弱指标 RSI20",
  adx_14d: "14 日平均趋向指数 ADX", plus_di_14d: "14 日上升方向指标 +DI", minus_di_14d: "14 日下降方向指标 −DI",
  kdj_k_9_3_3: "KDJ · K 值", kdj_d_9_3_3: "KDJ · D 值", kdj_j_9_3_3: "KDJ · J 值",
  operating_cash_yield: "经营现金流收益率", industry_size_neutral_value: "行业和规模中性价值",
};

export function factorHistoryUnit(unit: string | null | undefined): { unit: HistoryUnit; unitLabel?: string } {
  if (unit === "CNY/share") return { unit: "price" };
  if (unit === "CNY") return { unit: "money" };
  if (unit === "percent" || unit === "%") return { unit: "number", unitLabel: "%（原值）" };
  if (unit === "points") return { unit: "number", unitLabel: "点数" };
  if (unit === "ratio" || unit === "fraction") return { unit: "number", unitLabel: "比率" };
  return { unit: "number", unitLabel: unit || "单位未声明" };
}

export function savedFactorSeries(report: OpenApiSchemas["FactorValuesRead"], symbol: string, factor = report.factor, display = symbol): MetricSeries {
  return {
    subject: { source: "fixed-factor", name: `${display} · 固定因子`, symbol, configurationId: report.configuration_id,
      datasetId: report.dataset_id, factor, paged: Boolean(report.page), start: report.start, end: shiftHistoryDate(report.end, -1),
      definitionHash: factor === report.factor ? report.definition_hash : undefined },
    metric: { key: "value", label: names[factor] ?? factor, ...(factor === report.factor ? factorHistoryUnit(report.unit) : { unit: "number" }) },
  };
}

export async function readFixedFactorHistory(token: string, source: FixedFactorHistory, range: ChartDateRange, signal: AbortSignal) {
  const start = range.start < source.start ? source.start : range.start;
  const end = range.end > source.end ? source.end : range.end;
  const client = new DataPlatformClient(token);
  const points = new Map<string, HistoryPoint>();
  const cursors = new Set<string>();
  let cursor: string | null = null;
  let unit: string | null = null;
  let interrupted = false;
  if (start <= end) do {
    const result: OpenApiSchemas["FactorValuesRead"] | null = await client.getFactorValues(source.configurationId, source.factor, signal, source.paged
      ? { start, end: shiftHistoryDate(end, 1), symbols: [source.symbol], cursor } : undefined).catch((error: unknown) => {
      const revoked = error instanceof ApiClientError && (error.isPermissionDenied || [404, 409].includes(error.status));
      if (revoked || signal.aborted || !points.size) throw error;
      return null;
    });
    if (!result) {
      interrupted = true;
      break;
    }
    if (result.dataset_id !== source.datasetId || (source.definitionHash && result.definition_hash !== source.definitionHash)) {
      throw new Error("固定因子版本已变化，请重新打开原数据集。");
    }
    unit = result.unit;
    for (const row of result.rows) {
      if (row.entity_id !== source.symbol || row.sample_date < start || row.sample_date > end) continue;
      const known = row.feature_known_at ? new Date(row.feature_known_at) : undefined;
      points.set(row.sample_date, { date: row.sample_date, values: { value: row.value },
        availableOn: known && Number.isFinite(known.getTime()) ? todayChinaIsoDate(known) : undefined,
        detail: row.feature_known_at ? `可知时间 ${row.feature_known_at}` : null });
    }
    cursor = result.page?.next_cursor ?? null;
    if (cursor && cursors.has(cursor)) {
      interrupted = true;
      break;
    }
    if (cursor) cursors.add(cursor);
  } while (cursor);
  return { points: [...points.values()].sort((a, b) => a.date.localeCompare(b.date)),
    unit: factorHistoryUnit(unit), interrupted, hasEarlier: range.start > source.start };
}
