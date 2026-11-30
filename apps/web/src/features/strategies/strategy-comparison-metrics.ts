import type { HistoryMetric, HistorySubject } from "@/features/metrics/metric-history";
import type { StrategyWatchCode, StrategyWatchTarget } from "@/lib/api/strategy-watch";

import { instrumentHistorySubject, marketMeasures, strategyObservations, type MeasureKey } from "./strategy-observation-metrics";

type Role = "信号" | "佐证" | "风险";
type Scope = "annual" | "quarterly" | "peers" | "events" | "theme";

export type BoardMetric = HistoryMetric & {
  role: Role;
  source?: Scope;
  reference?: { value: number; label: string };
  note?: string;
  sampleKey?: string;
};

function observed(key: MeasureKey, role: Role, chart: HistoryMetric["chart"] = "line", baseline?: string): BoardMetric {
  const { label, unit } = marketMeasures([key], {})[0];
  return { key, label, unit, chart, role, reference: baseline ? { value: 0, label: baseline } : undefined };
}

const surprise: BoardMetric = { key: "surprise", label: "全年 EPS 预期差", unit: "percent", role: "信号", source: "annual", chart: "points",
  reference: { value: 0, label: "符合预期" }, sampleKey: "institutions", note: "按年报首次正式披露日展示，使用首个业绩信息公开前可得的机构预测。结合报告期和机构样本阅读。" };
const sue: BoardMetric = { key: "sue", label: "标准化盈余惊喜（SUE）", unit: "number", role: "信号", source: "quarterly", chart: "points",
  reference: { value: 0, label: "历史同比基准" }, sampleKey: "sueSamples", note: "按正式披露日展示，只使用此前公开的可比单季度 EPS。" };
const annualEps: BoardMetric = { key: "annualEps", label: "全年基本每股收益（EPS）", unit: "eps", role: "佐证", source: "annual", chart: "points",
  note: "按首次正式披露日展示。不同公司的每股收益受股本口径影响，主要用于比较各自的经营变化。" };
const momentumRank: BoardMetric = { key: "momentumRank", label: "同行残差动量排名", unit: "rank", role: "佐证", source: "peers", chart: "points",
  sampleKey: "momentumSamples", note: "按当时的申万一级行业计算，第 1 名最靠前。不同标的的行业和排名分母可能不同。" };
const reversalRank: BoardMetric = { ...momentumRank, key: "reversalRank", label: "同行残差反转排名", sampleKey: "reversalSamples" };
const announcements: BoardMetric = { key: "announcements", label: "公司公告披露数量", unit: "count", role: "佐证", source: "events", chart: "bar",
  note: "仅展示有披露记录的日期。通过单标的历史可查看公告标题、时间和原文。" };
const themeAdvance: BoardMetric = { key: "advance", label: "关联题材成分上涨占比", unit: "percent", role: "佐证", source: "theme",
  note: "比较所跟踪股票当前关联的题材。每个历史观测日使用当时可得的题材成分。" };
const themeBreadth: BoardMetric = { ...themeAdvance, key: "aboveMa20", label: "关联题材成分站上 20 日均线占比" };

const curatedMetrics: Record<StrategyWatchCode, BoardMetric[]> = {
  A1: [surprise, sue, observed("gap", "佐证", "line", "零收益"), observed("relative5", "佐证", "line", "与基准持平"), observed("amountRatio", "风险")],
  A2: [observed("momentum60", "信号", "line", "零收益"), observed("slope60", "信号", "line", "零斜率"), annualEps, observed("pe", "佐证"), observed("maximumDrawdown", "风险", "area")],
  B1: [observed("momentum20", "信号", "line", "零收益"), observed("relative20", "信号", "line", "与基准持平"), observed("slope20", "佐证"), observed("amount", "风险"), observed("volatility", "风险")],
  B2: [observed("relative20", "信号", "line", "与基准持平"), observed("relative60", "信号", "line", "与基准持平"), observed("intraday", "佐证"), observed("gap", "佐证"), observed("volatility", "风险")],
  C1: [observed("breakout20", "信号", "line", "此前 20 日最高价"), observed("rm20", "信号", "line", "零残差"), momentumRank, observed("extension", "风险")],
  C2: [observed("rm5", "信号", "line", "零残差"), observed("momentum5", "信号", "line", "零收益"), observed("slope60", "佐证"), momentumRank, observed("drawdown", "风险", "area")],
  C3: [observed("acceleration", "信号", "line", "零加速度"), observed("residualAcceleration", "信号", "line", "零加速度"), momentumRank, observed("extension", "风险"), observed("volatility", "风险")],
  D1: [observed("drawdown", "信号", "area"), observed("breakout5", "信号", "line", "此前 5 日最高价"), observed("momentum5", "佐证", "line", "零收益"), observed("volatility", "风险")],
  D2: [observed("drawdown", "信号", "area"), observed("breakout5", "信号", "line", "此前 5 日最高价"), observed("relative5", "佐证", "line", "与基准持平"), observed("volatility", "风险")],
  E1: [observed("rr10", "信号", "line", "零残差"), observed("breakout5", "信号", "line", "此前 5 日最高价"), reversalRank, observed("drawdown", "风险", "area")],
  E2: [observed("gap", "信号", "line", "零收益"), observed("rr10", "信号", "line", "零残差"), announcements, reversalRank, observed("drawdown", "风险", "area")],
  F1: [observed("change", "信号", "line", "零收益"), observed("amountRatio", "佐证"), observed("intraday", "佐证"), observed("gap", "风险", "line", "零收益")],
  F2: [observed("amountRatio", "信号"), observed("intraday", "信号", "line", "零收益"), announcements, themeAdvance, themeBreadth, observed("gap", "风险", "line", "零收益")],
};

const riskMeasures = new Set<MeasureKey>([
  "amount", "amountRatio", "turnover", "volumeRatio", "atr20", "extension", "volatility", "drawdown", "maximumDrawdown",
]);

export function boardComparisonMetrics(code: StrategyWatchCode) {
  const curated = curatedMetrics[code];
  const { primary, extra } = strategyObservations[code];
  const keys = new Set<MeasureKey>([...primary, ...extra]);
  curated.forEach(({ key }) => keys.delete(key as MeasureKey));
  return [...curated, ...[...keys].map((key) => observed(key, riskMeasures.has(key) ? "风险" : "佐证"))];
}

export function comparisonSubject(metric: BoardMetric, target: StrategyWatchTarget, kind: "stock" | "fund"): HistorySubject | undefined {
  if (!target.eligible || !target.quote_symbol || metric.source === "theme") return undefined;
  if (!metric.source) return instrumentHistorySubject(target, kind, metric.key as MeasureKey);
  return { scope: metric.source, kind, symbol: target.quote_symbol, name: target.name };
}
