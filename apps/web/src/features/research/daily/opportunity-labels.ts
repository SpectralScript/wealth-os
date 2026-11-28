import type { OpportunityState, ResearchDesk } from "@/lib/api/research-opportunities";

export const opportunityStates = {
  observed: "发现机会", researching: "研究假设", confirming: "等待右侧确认", review: "证据与风险审核",
  paper: "纸面跟踪", monitoring: "持有与反馈", invalidated: "假设失效", closed: "已结束", reviewed: "已复盘",
} satisfies Record<OpportunityState, string>;

export const routingStatuses = {
  paused: "暂停新增", observe: "继续观察", experiment: "独立实验", paper: "纸面跟踪",
  needs_evidence: "补证据", review: "可核对候选",
} as const;

export const routingExplanation = {
  market_risk: "市场风险规则暂停新增机会，已持有的模拟记录仍可复核。",
  market_data: "收盘市场证据尚不完整，保持现金观察。",
  market_confirmation: "市场状态尚待确认，保持现金观察。",
  no_qualified_edge: "当前路由未找到具备独立认证和有效证据的新增机会。",
  case_review_required: "有策略可进入研究复核，具体证据卡仍需补齐。",
  qualified_research: "已有证据卡通过复核，可继续人工研究。",
} satisfies Record<ResearchDesk["reason"], string>;

export const checkLabels = {
  market_fit: "市场环境与策略匹配", certified_edge: "成本后净优势已验证", profit_driver: "盈利来源已明确",
  right_confirmation: "右侧确认已形成", verified_facts: "产业与事件证据可核验", historical_risk: "历史收益与尾部风险",
  failure_condition: "初始风险与失败条件", holding_exit: "反馈窗口与退出规则",
  execution_feasibility: "成交可行性与交易制度", portfolio_human: "组合风险与人工审核",
} as const;

export const marketNames = {
  M0: "待分类", M1: "普涨趋势", M2: "结构性牛市", M3: "快速震荡轮动",
  M4: "下跌后修复", M5: "持续下跌", M6: "系统性风险",
} as const;

const percentages = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
export const percent = (value: number | string | null | undefined) => value != null ? percentages.format(Number(value)) : "—";

export type DailyAccess = { token: string; owner: string; canManage: boolean };
