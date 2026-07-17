import { buildDataQualityActionItems } from "@/features/data/data-item-model";

import type { DashboardSnapshot } from "./dashboard-action-model";

export type DashboardWorkflowIconKey =
  | "data"
  | "ledger"
  | "research"
  | "risk"
  | "execution"
  | "review";

export type DashboardWorkflowStatus = "completed" | "action" | "waiting" | "blocked";

export type DashboardWorkflowActionType = "link" | "portfolio-setup";

export type DashboardWorkflowStep = {
  key: string;
  title: string;
  description: string;
  evidence: string;
  href: string;
  iconKey: DashboardWorkflowIconKey;
  status: DashboardWorkflowStatus;
  statusLabel: string;
  actionLabel?: string;
  actionType: DashboardWorkflowActionType;
  isCurrent: boolean;
};

export type DashboardWorkflow = {
  completedCount: number;
  totalCount: number;
  currentStep: DashboardWorkflowStep | null;
  steps: DashboardWorkflowStep[];
};

type StepInput = Omit<DashboardWorkflowStep, "isCurrent">;

export function buildDashboardWorkflow(snapshot: DashboardSnapshot): DashboardWorkflow {
  const steps = [
    buildDataStep(snapshot),
    buildLedgerStep(snapshot),
    buildResearchStep(snapshot),
    buildPlanAndRiskStep(snapshot),
    buildExecutionStep(snapshot),
    buildReviewStep(snapshot),
  ];
  const emergencyStep = steps.find(
    (step) => step.key === "risk" && step.status === "blocked",
  );
  const currentKey =
    emergencyStep?.key ??
    steps.find((step) => step.status === "blocked")?.key ??
    steps.find((step) => step.status === "action")?.key ??
    null;
  const resolvedSteps = steps.map((step) => ({
    ...step,
    isCurrent: step.key === currentKey,
  }));

  return {
    completedCount: resolvedSteps.filter((step) => step.status === "completed").length,
    totalCount: resolvedSteps.length,
    currentStep: resolvedSteps.find((step) => step.isCurrent) ?? null,
    steps: resolvedSteps,
  };
}

export function buildDashboardWorkflowSteps(snapshot: DashboardSnapshot): DashboardWorkflowStep[] {
  return buildDashboardWorkflow(snapshot).steps;
}

function buildDataStep(snapshot: DashboardSnapshot): StepInput {
  const data = snapshot.data;
  const items = data?.dimensions.flatMap((category) => category.items) ?? [];
  const configuredCount = items.filter((item) => Boolean(item.primary_provider_code)).length;
  const readyCount = data?.summary.ready_dataset_count ?? 0;
  const issueCount = data?.summary.open_quality_issue_count ?? 0;
  const dataAction = buildDataQualityActionItems(data)[0];

  if (!data) {
    return step({
      key: "data",
      title: "建立可信数据基础",
      description: "先恢复数据概览，才能判断研究与交易使用的依据是否可靠。",
      evidence: "当前无法读取数据状态。",
      href: "/data/items",
      iconKey: "data",
      status: "blocked",
      statusLabel: "状态未知",
      actionLabel: "检查数据中心",
    });
  }

  if (issueCount > 0) {
    return step({
      key: "data",
      title: "建立可信数据基础",
      description: "数据质量问题可能改变信号、风控和绩效口径，修复前不推进新计划。",
      evidence: `${readyCount} 个数据集可用，${issueCount} 个质量问题待处理。`,
      href: dataAction?.href ?? "/data/items",
      iconKey: "data",
      status: "action",
      statusLabel: "质量待处理",
      actionLabel: dataAction?.actionLabel ?? "处理数据质量",
    });
  }

  if (configuredCount === 0) {
    return step({
      key: "data",
      title: "建立可信数据基础",
      description: "选择至少一个核心数据项的主数据源，再执行首次同步。",
      evidence: `${items.length} 个数据项中尚无主数据源配置。`,
      href: "/data/sources",
      iconKey: "data",
      status: "action",
      statusLabel: "需要配置",
      actionLabel: "配置主数据源",
    });
  }

  if (readyCount === 0) {
    return step({
      key: "data",
      title: "建立可信数据基础",
      description: "主数据源已经保存，下一步执行同步并形成可追溯的数据证据。",
      evidence: `${configuredCount} 个数据项已配置，尚无可用数据集。`,
      href: "/data/runs",
      iconKey: "data",
      status: "action",
      statusLabel: "等待首次同步",
      actionLabel: "执行首次同步",
    });
  }

  return step({
    key: "data",
    title: "建立可信数据基础",
    description: "数据来源、同步和质量证据已经具备，可继续研究判断。",
    evidence: `${readyCount} 个数据集可用，当前无开放质量问题。`,
    href: "/data/items",
    iconKey: "data",
    status: "completed",
    statusLabel: "已就绪",
    actionLabel: "查看数据证据",
  });
}

function buildLedgerStep(snapshot: DashboardSnapshot): StepInput {
  const accountCount =
    snapshot.trading?.summary.account_count ?? snapshot.settings?.summary.active_account_count ?? 0;
  const portfolioCount = snapshot.trading?.summary.portfolio_count ?? 0;

  if (accountCount === 0) {
    return step({
      key: "ledger",
      title: "建立模拟投资账本",
      description: "创建组合和模拟现金账户，承接计划、风控、持仓和复盘事实。",
      evidence: "尚无账本账户；此动作不会开启实盘交易。",
      href: "/settings/trading-access",
      iconKey: "ledger",
      status: "action",
      statusLabel: "需要初始化",
      actionLabel: "创建模拟账本",
      actionType: "portfolio-setup",
    });
  }

  return step({
    key: "ledger",
    title: "建立模拟投资账本",
    description: "组合与账户边界已经明确，可以记录现金、持仓和计划。",
    evidence: `${portfolioCount} 个组合，${accountCount} 个账本账户。`,
    href: "/trading/positions",
    iconKey: "ledger",
    status: "completed",
    statusLabel: "已建立",
    actionLabel: "查看账户与持仓",
  });
}

function buildResearchStep(snapshot: DashboardSnapshot): StepInput {
  const dataReady = (snapshot.data?.summary.ready_dataset_count ?? 0) > 0;
  const research = snapshot.research;
  const activeSignalCount = snapshot.signals?.filter((signal) => signal.status === "active").length ?? 0;

  if (!dataReady) {
    return step({
      key: "research",
      title: "形成可复现研究结论",
      description: "等待数据基础就绪后，再建立标的池、验证策略并确认信号。",
      evidence: "上游数据尚未达到可研究状态。",
      href: "/research/overview",
      iconKey: "research",
      status: "waiting",
      statusLabel: "等待数据",
    });
  }

  if (!research) {
    return step({
      key: "research",
      title: "形成可复现研究结论",
      description: "进入研究中心核对市场、标的、策略和回测证据。",
      evidence: `${activeSignalCount} 条活跃信号。`,
      href: "/research/overview",
      iconKey: "research",
      status: "action",
      statusLabel: "需要核对",
      actionLabel: "进入研究中心",
    });
  }

  if (research.marketCount === 0) {
    return researchAction("先补齐市场规则和交易日历。", "尚未配置市场规则。", "/research/market-rules", "补齐市场规则");
  }

  if (research.instrumentCount === 0 || research.watchlistItemCount === 0) {
    return researchAction(
      "建立候选标的池，并为每个标的保留进入研究的理由。",
      `${research.instrumentCount} 个基础标的，${research.watchlistItemCount} 个观察标的。`,
      "/research/instrument-pool",
      "建立候选标的池",
    );
  }

  if (research.strategyCount === 0) {
    return researchAction(
      "把研究假设沉淀为有版本的策略，再运行可复现验证。",
      `${research.watchlistItemCount} 个观察标的，尚无研究策略。`,
      "/research/strategy-validation",
      "创建研究策略",
    );
  }

  if (research.backtestCount === 0) {
    return researchAction(
      "策略已有版本，但必须先用明确的数据区间、费用和滑点完成验证。",
      `${research.strategyCount} 个策略，尚无回测证据。`,
      "/research/strategy-validation",
      "运行策略验证",
    );
  }

  if (activeSignalCount === 0) {
    return researchAction(
      "回测证据已经存在，继续运行策略并筛选值得进入计划的信号。",
      `${research.strategyCount} 个策略，${research.backtestCount} 次回测，当前无活跃信号。`,
      "/research/strategy-validation",
      "生成研究信号",
    );
  }

  return researchAction(
    "逐条确认信号的证据、失效条件和交易前约束，再决定是否生成计划。",
    `${activeSignalCount} 条活跃信号等待研究确认。`,
    "/research/signal-desk",
    "确认研究信号",
  );
}

function buildPlanAndRiskStep(snapshot: DashboardSnapshot): StepInput {
  const trading = snapshot.trading;
  const hasLedger = (trading?.summary.account_count ?? 0) > 0;
  const dataIssueCount = snapshot.data?.summary.open_quality_issue_count ?? 0;
  const activeSignalCount = snapshot.signals?.filter((signal) => signal.status === "active").length ?? 0;
  const emergencyStop =
    Boolean(snapshot.settings?.summary.emergency_stop_active) ||
    Boolean(trading?.summary.emergency_stop_active);

  if (emergencyStop) {
    return step({
      key: "risk",
      title: "形成计划并通过风控",
      description: "紧急停止已经启用，任何新计划和订单都必须暂停。",
      evidence: "交易安全门处于阻断状态。",
      href: "/settings/trading-access",
      iconKey: "risk",
      status: "blocked",
      statusLabel: "安全阻断",
      actionLabel: "处理交易安全门",
    });
  }

  if (!hasLedger) {
    return waitingStep("risk", "形成计划并通过风控", "等待模拟投资账本建立。", "/trading/plans", "risk");
  }

  if (dataIssueCount > 0) {
    return step({
      key: "risk",
      title: "形成计划并通过风控",
      description: "开放的数据质量问题可能改变计划数量、价格或风险边界。",
      evidence: `${dataIssueCount} 个数据质量问题阻止新计划推进。`,
      href: buildDataQualityActionItems(snapshot.data)[0]?.href ?? "/data/items",
      iconKey: "risk",
      status: "blocked",
      statusLabel: "数据阻断",
      actionLabel: "先修复数据",
    });
  }

  const summary = trading?.summary;
  if ((summary?.block_order_plan_count ?? 0) > 0) {
    return riskAction(`${summary?.block_order_plan_count ?? 0} 个计划被风控阻断。`, "处理阻断计划");
  }
  if ((summary?.pending_risk_count ?? 0) > 0) {
    return riskAction(`${summary?.pending_risk_count ?? 0} 个计划等待交易前检查。`, "执行风控检查");
  }
  if ((summary?.warn_order_plan_count ?? 0) > 0) {
    return riskAction(`${summary?.warn_order_plan_count ?? 0} 个预警计划等待理由或拒绝。`, "处理预警计划");
  }
  if ((summary?.pass_order_plan_count ?? 0) > 0) {
    return step({
      key: "risk",
      title: "形成计划并通过风控",
      description: "计划已经通过交易前检查，可以进入人工确认和模拟执行。",
      evidence: `${summary?.pass_order_plan_count ?? 0} 个计划已通过风控。`,
      href: "/trading/plans",
      iconKey: "risk",
      status: "completed",
      statusLabel: "已通过",
      actionLabel: "查看已通过计划",
    });
  }
  if (activeSignalCount > 0) {
    return step({
      key: "risk",
      title: "形成计划并通过风控",
      description: "把已确认的研究信号转为包含理由、数量和失效条件的交易计划。",
      evidence: `${activeSignalCount} 条活跃信号可进入计划判断。`,
      href: "/trading/plans",
      iconKey: "risk",
      status: "action",
      statusLabel: "等待计划",
      actionLabel: "创建交易计划",
    });
  }

  return waitingStep("risk", "形成计划并通过风控", "等待研究形成可执行信号。", "/research/signal-desk", "risk");
}

function buildExecutionStep(snapshot: DashboardSnapshot): StepInput {
  const summary = snapshot.trading?.summary;
  const emergencyStop =
    Boolean(snapshot.settings?.summary.emergency_stop_active) || Boolean(summary?.emergency_stop_active);

  if (emergencyStop) {
    return step({
      key: "execution",
      title: "人工确认并模拟执行",
      description: "安全门阻断期间不允许提交或模拟成交。",
      evidence: "紧急停止已启用。",
      href: "/settings/trading-access",
      iconKey: "execution",
      status: "blocked",
      statusLabel: "禁止执行",
      actionLabel: "检查安全门",
    });
  }
  if ((summary?.submitted_order_count ?? 0) > 0) {
    return step({
      key: "execution",
      title: "人工确认并模拟执行",
      description: "跟踪已提交订单，确认成交、撤单或异常回报。",
      evidence: `${summary?.submitted_order_count ?? 0} 笔订单等待执行跟踪。`,
      href: "/trading/execution",
      iconKey: "execution",
      status: "action",
      statusLabel: "执行中",
      actionLabel: "跟踪订单执行",
    });
  }
  if ((summary?.trade_count ?? 0) > 0) {
    return step({
      key: "execution",
      title: "人工确认并模拟执行",
      description: "订单执行事实已经形成，可进入交易归因和复盘。",
      evidence: `${summary?.trade_count ?? 0} 条成交记录。`,
      href: "/trading/records",
      iconKey: "execution",
      status: "completed",
      statusLabel: "已形成成交",
      actionLabel: "查看成交记录",
    });
  }
  if ((summary?.pass_order_plan_count ?? 0) > 0) {
    return step({
      key: "execution",
      title: "人工确认并模拟执行",
      description: "核对计划理由与风险结果后，由用户明确确认模拟提交。",
      evidence: `${summary?.pass_order_plan_count ?? 0} 个计划可进入人工确认。`,
      href: "/trading/plans",
      iconKey: "execution",
      status: "action",
      statusLabel: "等待确认",
      actionLabel: "确认并提交计划",
    });
  }

  return waitingStep("execution", "人工确认并模拟执行", "等待计划通过风控。", "/trading/plans", "execution");
}

function buildReviewStep(snapshot: DashboardSnapshot): StepInput {
  const review = snapshot.review;
  const tradeCount = snapshot.trading?.summary.trade_count ?? 0;
  const hasPortfolio = Boolean(snapshot.trading?.context.portfolio_id);

  if (!hasPortfolio) {
    return waitingStep("review", "完成归因与复盘", "等待投资账本建立。", "/reviews/journal", "review");
  }
  if (!review) {
    return step({
      key: "review",
      title: "完成归因与复盘",
      description: "恢复复盘概览后，核对成交归因、纪律和改进动作。",
      evidence: "当前无法确认本期复盘覆盖情况。",
      href: "/reviews/overview",
      iconKey: "review",
      status: "action",
      statusLabel: "需要核对",
      actionLabel: "检查复盘状态",
    });
  }
  if (tradeCount > review.trade_review_count) {
    return reviewAction(`${tradeCount - review.trade_review_count} 条成交尚未完成交易归因。`, "/reviews/trades", "补充交易归因");
  }
  if (review.open_action_item_count > 0) {
    return reviewAction(`${review.open_action_item_count} 个改进动作尚未闭环。`, "/reviews/journal", "闭环改进动作");
  }
  if (review.daily_review_count === 0) {
    return reviewAction("本期尚未形成每日复盘记录。", "/reviews/journal", "记录每日复盘");
  }

  return step({
    key: "review",
    title: "完成归因与复盘",
    description: "成交事实、判断偏差和改进动作已经回写到下一轮决策。",
    evidence: `${review.daily_review_count} 次每日复盘，当前无待闭环动作。`,
    href: "/reviews/overview",
    iconKey: "review",
    status: "completed",
    statusLabel: "本期已闭环",
    actionLabel: "查看复盘结论",
  });
}

function step(input: Omit<StepInput, "actionType"> & { actionType?: DashboardWorkflowActionType }): StepInput {
  return { ...input, actionType: input.actionType ?? "link" };
}

function researchAction(description: string, evidence: string, href: string, actionLabel: string): StepInput {
  return step({
    key: "research",
    title: "形成可复现研究结论",
    description,
    evidence,
    href,
    iconKey: "research",
    status: "action",
    statusLabel: "需要推进",
    actionLabel,
  });
}

function riskAction(evidence: string, actionLabel: string): StepInput {
  return step({
    key: "risk",
    title: "形成计划并通过风控",
    description: "计划必须完成交易前检查；阻断不可绕过，预警必须记录理由。",
    evidence,
    href: "/trading/plans",
    iconKey: "risk",
    status: "action",
    statusLabel: "需要处理",
    actionLabel,
  });
}

function reviewAction(evidence: string, href: string, actionLabel: string): StepInput {
  return step({
    key: "review",
    title: "完成归因与复盘",
    description: "先记录事实，再归因判断与执行偏差，最后形成下次检查项。",
    evidence,
    href,
    iconKey: "review",
    status: "action",
    statusLabel: "需要闭环",
    actionLabel,
  });
}

function waitingStep(
  key: string,
  title: string,
  evidence: string,
  href: string,
  iconKey: DashboardWorkflowIconKey,
): StepInput {
  return step({
    key,
    title,
    description: "完成上游证据和门禁后，本步骤会自动进入可执行状态。",
    evidence,
    href,
    iconKey,
    status: "waiting",
    statusLabel: "等待上游",
  });
}
