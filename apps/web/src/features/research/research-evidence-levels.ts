import type { Conclusion } from "@/lib/api/research-synthesis";

export type ResearchEvidenceLevel = NonNullable<Conclusion["evidence_level"]>;

export const evidenceLevelLabels = {
  market_observation: "市场规律",
  factor_study: "因子研究",
  strategy_backtest: "策略回测",
  out_of_sample_forward: "样本外及前向验证",
} satisfies Record<ResearchEvidenceLevel, string>;

export const evidenceLevelScope = {
  market_observation: "记录现象、市场和时间尺度，供提出研究假设。",
  factor_study: "记录因子、样本、微盘处理及多重检验口径。",
  strategy_backtest: "记录策略规则、成交约束、成本和对照基准。",
  out_of_sample_forward: "关联事前冻结的假设方案和与之匹配的真实归档行情回测。",
} satisfies Record<ResearchEvidenceLevel, string>;
