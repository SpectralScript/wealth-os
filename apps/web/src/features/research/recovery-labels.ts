import { businessNumberLabel } from "@/lib/business-number";

export const recoveryPhases = {
  PH0: "超跌形成", PH1: "抛压衰竭", PH2: "右侧修复", PH3: "修复延续",
} as const;

export const recoveryTimelinePhases = { ...recoveryPhases, FAIL: "修复失效", END: "周期结束" } as const;
export type RecoveryTimelinePhase = keyof typeof recoveryTimelinePhases;
export const recoveryPhaseLabel = (phase: RecoveryTimelinePhase) => businessNumberLabel("REC",
  phase === "FAIL" ? 4 : phase === "END" ? 5 : phase.slice(2), recoveryTimelinePhases[phase]);
export const recoveryTransitionReasons: Record<string, string> = {
  oversold: "进入历史深回撤区间", selling_exhaustion: "事件未创新低且抛压减弱", new_event_low: "再创新低，退回超跌观察",
  confirmed: "广度、突破、空间和准入条件通过", feedback_passed: "模拟成交后第三日反馈通过",
  risk_veto: "独立风险否决", local_risk: "行业风险或基本面证据否决", repair_low: "收盘跌破初始结构失效价", breadth_failure: "广度恶化且收盘跌破五日均线",
  weak_feedback: "第三日反馈不足", atr_protection: "收盘跌破已生效的保护线", holding_period: "达到最长持有期",
  confirmation_expired: "观察期满，尚未确认", candidate_window_ended: "候选跟踪窗口结束", entry_unfilled: "次日模拟入场受阻", settled: "模拟退出已成交",
};

export const recoveryMarketCohorts = {
  rising: "中期上行 · 回调修复", falling: "中期下行 · 反弹修复",
  range: "中期震荡 · 价格修复", unknown: "环境证据待齐",
} as const;
