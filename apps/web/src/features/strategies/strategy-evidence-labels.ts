import { businessNumberLabel } from "@/lib/business-number";
import type { StrategyEvidence, StrategyEvidenceCommand } from "@/lib/api/strategy-versions";

import { strategyDisplayCode } from "./strategy-display";

export type EvidenceCheck = StrategyEvidenceCommand["checks"][number];
export type EvidenceStage = EvidenceCheck["stage"];
export type EvidenceRevision = NonNullable<StrategyEvidence["current"]>;
export type EdgeHypothesis = NonNullable<StrategyEvidenceCommand["edge_hypothesis"]>;
export type EdgeCheck = EdgeHypothesis["checks"][number];
export type EdgeConditions = EdgeHypothesis["conditions"];

export const revenueLabels = {
  enterprise_value_growth: `${strategyDisplayCode("A2")} · 企业价值增长`,
  information_repricing: `${strategyDisplayCode("A1")} · 信息重新定价`,
  industry_selection: "行业选择收益",
  trend_persistence: "趋势延续收益",
  common_factor_recovery: "共同因素修复",
  idiosyncratic_reversal: "特异性价格修复",
  short_term_behavioral_premium: "短期行为溢价",
} satisfies Record<EdgeHypothesis["revenue_source"], string>;

export const edgeLayerLabels = {
  information_fundamentals: "信息与基本面优势",
  statistics_behavior: "统计与行为优势",
  timing_selection: "时机与机会选择优势",
  risk_execution: "风险与执行优势",
} satisfies Record<EdgeCheck["layer"], string>;

export const edgeConditionLabels = {
  universe: "股票池或 ETF 池",
  market_environment: "市场环境",
  signal: "信号及形成条件",
  execution: "执行与成交规则",
  holding_and_exit: "持有及退出规则",
  costs_and_constraints: "成本和交易约束",
} satisfies Record<keyof EdgeConditions, string>;

type StrategyFamily = StrategyEvidenceCommand["family"];

const families = {
  fundamental_revaluation: { code: "A", title: "基本面重估与产业趋势", short: "基本面重估" },
  sector_etf_rotation: { code: "B", title: "行业 ETF 趋势轮动", short: "行业 ETF 轮动" },
  leadership_momentum: { code: "C", title: "主线龙头与残差动量", short: "龙头动量" },
  market_rebound: { code: "D", title: "市场与行业超跌修复", short: "市场修复" },
  stock_reversal: { code: "E", title: "个股过度反应与残差反转", short: "残差反转" },
  sentiment_events: { code: "F", title: "情绪周期与短线事件", short: "情绪事件" },
} satisfies Record<StrategyFamily, { code: string; title: string; short: string }>;

function labelsByFamily(name: "title" | "short") {
  return Object.fromEntries(Object.entries(families).map(([family, definition]) => [
    family, `${strategyDisplayCode(definition.code)} · ${definition[name]}`,
  ])) as Record<StrategyFamily, string>;
}

export const familyLabels = labelsByFamily("title");
export const familyShortLabels = labelsByFamily("short");
export const familiesByCode = new Map(Object.entries(families).map(([family, { code }]) => [code, family as StrategyFamily]));

export const certificationLevels = {
  L0: "经济假设", L1: "外部实证", L2: "独立复现", L3: "成交约束回测",
  L4: "独立样本外", L5: "前向纸面验证", L6: "成熟策略候选",
} satisfies Record<StrategyEvidence["certification"]["level"], string>;

export const certificationLabel = (level: keyof typeof certificationLevels) => businessNumberLabel("CERT", level.slice(1), certificationLevels[level]);

export const stageLabels = {
  independent_replication: "独立复现",
  execution_backtest: "成交约束回测",
  out_of_sample: "样本外验证",
  forward_validation: "前向验证",
} satisfies Record<EvidenceStage, string>;

export const stageDescriptions = {
  independent_replication: "核对锁定的代码、数据和参数，以及独立复跑的结果。",
  execution_backtest: "核对成交规则、交易成本、基准和扣除成本后的结果。",
  out_of_sample: "核对预先固定的样本外区间、参数和结果。",
  forward_validation: "核对事前冻结的规则与此后逐期记录的结果。",
} satisfies Record<EvidenceStage, string>;

export const outcomeLabels = {
  passed: "人工复核通过",
  failed: "未通过",
  inconclusive: "证据不足",
} satisfies Record<EvidenceCheck["outcome"], string>;
