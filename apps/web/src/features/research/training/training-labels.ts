import { businessNumberLabel } from "@/lib/business-number";
import type { AttemptSummary, TrainingReview } from "@/lib/api/research-training";

export type TrainingAccess = { token: string; owner: string; canManage: boolean };

export const states = {
  awaiting: "待作答", sealed: "判断已锁定", revealed: "待复盘", reviewed: "已复盘",
} satisfies Record<AttemptSummary["state"], string>;

export const origins = {
  historical: "历史案例", demo: "合成练习",
} satisfies Record<AttemptSummary["origin"], string>;

export const outcomes = {
  gain: "净盈利", loss: "净亏损", flat: "净收益持平", no_fill: "未成交", unresolved: "尚未观察到完整结果",
} satisfies Record<NonNullable<AttemptSummary["outcome"]>, string>;

export const caseTypes = {
  industry_trend: "产业大趋势", earnings_drift: "盈余超预期漂移", sector_strength: "行业持续强势", leader_trend: "龙头主升浪",
  false_breakout: "假突破", normal_pullback: "正常回调", sector_fade: "主线退潮", recovery_success: "超跌修复成功",
  recovery_failure: "超跌修复失败", value_trap: "个股价值陷阱", limit_up_unfilled: "涨停无法成交",
  limit_down_locked: "跌停无法退出", reentry: "退出后重新上涨", other: "其他案例",
} satisfies Record<TrainingReview["case_type"], string>;

export const disciplines = { followed: "遵守规则", violated: "违反规则", uncertain: "证据不足" } satisfies Record<TrainingReview["discipline"], string>;

export const attributions = {
  supported: "当时证据支持判断", rule_defect: "规则或假设需要修订", execution: "成交与执行偏差",
  market_variance: "正常市场波动", insufficient: "归因证据不足",
} satisfies Record<TrainingReview["attribution"], string>;

export const trainingErrors = {
  ERR01: "市场环境判断错误", ERR02: "行业主线识别错误", ERR03: "盈利机制选择错误", ERR04: "数据或证据错误",
  ERR05: "企业受益逻辑错误", ERR06: "价格确认不足", ERR07: "价格偏离及风险距离过大", ERR08: "左侧等待时间过长",
  ERR09: "过早退出", ERR10: "退出过晚", ERR11: "组合风险集中", ERR12: "违反预定义规则", ERR13: "策略缺乏统计优势",
  ERR14: "正常概率性亏损", ERR15: "成交及成本估计错误", ERR16: "后视偏差或事后修改假设",
} satisfies Record<NonNullable<TrainingReview["codes"]>[number], string>;

export const trainingAttributionLabel = (code: keyof typeof trainingErrors) =>
  code === "ERR14" ? businessNumberLabel("OUT", 1, trainingErrors[code])
    : businessNumberLabel("ERR", code.slice(3), trainingErrors[code]);

export const trainingStageLabel = (code: string, title: string) =>
  /^T[1-6]$/.test(code) ? businessNumberLabel("TRN", code.slice(1), title) : title;

export const options = (values: Record<string, string>) =>
  Object.entries(values).map(([value, label]) => ({ value, label }));

export const trainingPct = (value: number | string | null | undefined) => value == null ? "—" :
  Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 }).format(Number(value));
