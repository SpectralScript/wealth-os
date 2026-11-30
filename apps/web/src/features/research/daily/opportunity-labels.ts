import type { OpportunityState, ResearchDesk } from "@/lib/api/research-opportunities";

export const opportunityStates = {
  observed: "发现机会", researching: "研究假设", confirming: "等待右侧确认", review: "证据与风险审核",
  paper: "纸面跟踪", monitoring: "持有与反馈", invalidated: "假设失效", closed: "已结束", reviewed: "已复盘",
} satisfies Record<OpportunityState, string>;

export const routingStatuses = {
  paused: "暂停新增", observe: "继续观察", experiment: "独立实验", paper: "纸面跟踪",
  needs_evidence: "待补充证据", review: "待复核",
} as const;

export const routingExplanation = {
  market_risk: "当前市场风险较高，暂停新增机会。已有模拟持仓仍可复核。",
  market_data: "收盘数据不足，继续保持现金观察。",
  market_confirmation: "市场状态尚待确认，保持现金观察。",
  no_qualified_edge: "目前没有符合策略认证和证据要求的新机会。",
  case_review_required: "部分策略可以进一步研究，具体机会仍需补齐证据。",
  qualified_research: "已有机会通过证据复核，可以继续研究。",
} satisfies Record<ResearchDesk["reason"], string>;

export const checkLabels = {
  market_fit: "市场环境与策略匹配", certified_edge: "已验证扣除成本后的优势", profit_driver: "盈利来源已明确",
  right_confirmation: "已出现右侧确认信号", verified_facts: "产业与事件证据可核验", historical_risk: "历史收益与尾部风险",
  failure_condition: "初始风险与失败条件", holding_exit: "反馈窗口与退出规则",
  execution_feasibility: "成交可行性与交易制度", portfolio_human: "组合风险与人工审核",
} as const;

const percentages = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
export const percent = (value: number | string | null | undefined) => value != null ? percentages.format(Number(value)) : "—";

export type DailyAccess = { token: string; owner: string; canManage: boolean };
