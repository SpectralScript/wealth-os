import { buildDataQualityActionItems } from "@/features/data/data-item-model";

import type { DashboardSnapshot } from "./dashboard-action-model";

export type DashboardWorkflowIconKey = "data" | "research" | "risk" | "plan" | "review";

export type DashboardWorkflowStep = {
  title: string;
  description: string;
  href: string;
  iconKey: DashboardWorkflowIconKey;
};

const workflowSteps: DashboardWorkflowStep[] = [
  {
    title: "确认数据",
    description: "行情、基础资料和数据质量先过一遍。",
    href: "/data/items",
    iconKey: "data",
  },
  {
    title: "确认研究信号",
    description: "确认活跃信号、标的画像和事件影响，再生成交易计划。",
    href: "/research/signal-desk",
    iconKey: "research",
  },
  {
    title: "检查风险",
    description: "处理预检查、阻断原因和安全开关。",
    href: "/trading/risk",
    iconKey: "risk",
  },
  {
    title: "处理计划",
    description: "只推进通过检查且理由完整的交易计划。",
    href: "/trading/plans",
    iconKey: "plan",
  },
  {
    title: "完成复盘",
    description: "把成交、判断和改进动作当天闭环。",
    href: "/reviews/journal",
    iconKey: "review",
  },
];

export function buildDashboardWorkflowSteps(snapshot: DashboardSnapshot): DashboardWorkflowStep[] {
  const hasEmergencyStop =
    Boolean(snapshot.settings?.summary.emergency_stop_active) ||
    Boolean(snapshot.trading?.summary.emergency_stop_active);
  const dataIssueCount = snapshot.data?.summary.open_quality_issue_count ?? 0;
  const openPlanCount = snapshot.trading?.summary.open_order_plan_count ?? 0;

  if (hasEmergencyStop) {
    return replacePlanStep({
      title: "处理交易安全门",
      description: "紧急停止处于启用状态，先处理交易保护，再恢复后续交易动作。",
      href: "/settings/trading-access",
    });
  }

  if (dataIssueCount === 0 || openPlanCount === 0) {
    return workflowSteps;
  }

  const dataAction = buildDataQualityActionItems(snapshot.data)[0];

  return replacePlanStep({
    title: "暂缓交易计划",
    description: `先处理 ${dataIssueCount} 个数据质量问题，再推进计划。`,
    href: dataAction?.href ?? "/data/items",
  });
}

function replacePlanStep(replacement: Pick<DashboardWorkflowStep, "title" | "description" | "href">) {
  return workflowSteps.map((step) =>
    step.iconKey === "plan"
      ? {
          ...step,
          ...replacement,
        }
      : step,
  );
}
