import type { ActionListItem } from "@/components/layout/action-list";
import type { StatusTone } from "@/components/ui/status-pill";
import type { TradingOverviewSummaryRead, TradingPendingActionRead } from "@/types/trading";

function actionTone(severity: string): StatusTone {
  if (severity === "critical") {
    return "failed";
  }

  if (severity === "warning") {
    return "degraded";
  }

  return "neutral";
}

function actionLabel(severity: string) {
  if (severity === "critical") {
    return "高优先级";
  }

  if (severity === "warning") {
    return "待处理";
  }

  return "跟踪";
}

function recordAnchor(prefix: string, subjectId: string | null) {
  return subjectId ? `#${prefix}-${encodeURIComponent(subjectId)}` : "";
}

function actionHref(subjectType: string, subjectId: string | null) {
  if (subjectType === "order_plan") {
    return `/trading/plans${recordAnchor("order-plan", subjectId)}`;
  }

  if (subjectType === "order") {
    return `/trading/execution${recordAnchor("order", subjectId)}`;
  }

  if (subjectType === "trade") {
    const params = new URLSearchParams();
    if (subjectId) {
      params.set("trade_id", subjectId);
    }
    const query = params.toString();
    return query ? `/reviews/trades?${query}` : "/reviews/trades";
  }

  if (subjectType === "data_quality_issue" || subjectType === "data_quality") {
    return "/data/quality";
  }

  if (subjectType === "strategy_signal" || subjectType === "signal") {
    if (!subjectId) {
      return "/research/signal-desk";
    }
    const params = new URLSearchParams({ signal_id: subjectId });
    return `/research/signal-desk?${params.toString()}`;
  }

  if (subjectType === "corporate_action") {
    return "/trading/positions";
  }

  return "/trading/risk";
}

function actionCtaLabel(subjectType: string) {
  if (subjectType === "order_plan") {
    return "去检查交易计划";
  }

  if (subjectType === "order") {
    return "去跟踪订单执行";
  }

  if (subjectType === "trade") {
    return "去补充交易复盘";
  }

  if (subjectType === "data_quality_issue" || subjectType === "data_quality") {
    return "去处理数据质量";
  }

  if (subjectType === "strategy_signal" || subjectType === "signal") {
    return "去确认研究信号";
  }

  if (subjectType === "corporate_action") {
    return "去核对公司行动";
  }

  return "去检查风控";
}

export function buildTradingActionItems(
  actions: TradingPendingActionRead[],
): ActionListItem[] {
  return actions.map((action) => ({
    title: action.title,
    description: action.description,
    label: actionLabel(action.severity),
    actionLabel: actionCtaLabel(action.subject_type),
    tone: actionTone(action.severity),
    href: actionHref(action.subject_type, action.subject_id),
  }));
}

export function buildTradingOverviewActionItems(
  actions: TradingPendingActionRead[],
  summary: TradingOverviewSummaryRead,
): ActionListItem[] {
  const actionItems = buildTradingActionItems(actions);
  if (actionItems.length > 0) {
    return actionItems;
  }

  const fallbackItems: ActionListItem[] = [];

  if (summary.pending_risk_count > 0) {
    fallbackItems.push({
      title: "有交易计划等待预检查",
      description: `${summary.pending_risk_count} 个计划需要完成交易前风控检查，检查通过后再进入人工确认。`,
      label: "交易计划",
      actionLabel: "去执行预检查",
      tone: "degraded",
      href: "/trading/plans",
    });
  }

  if (summary.warn_order_plan_count > 0) {
    fallbackItems.push({
      title: "有预警计划需要说明",
      description: `${summary.warn_order_plan_count} 个计划触发预警，需补充理由或主动拒绝。`,
      label: "预警",
      actionLabel: "去说明预警计划",
      tone: "degraded",
      href: "/trading/plans",
    });
  }

  if (summary.submitted_order_count > 0) {
    fallbackItems.push({
      title: "有订单等待执行跟踪",
      description: `${summary.submitted_order_count} 笔订单已提交，需跟踪成交、撤单或异常回报。`,
      label: "订单执行",
      actionLabel: "去跟踪订单",
      tone: "neutral",
      href: "/trading/execution",
    });
  }

  if (summary.open_data_quality_issue_count > 0) {
    fallbackItems.push({
      title: "交易数据质量需要确认",
      description: `${summary.open_data_quality_issue_count} 个数据质量问题可能影响交易判断，先处理后再批准计划。`,
      label: "数据质量",
      actionLabel: "去处理数据质量",
      tone: "degraded",
      href: "/data/quality",
    });
  }

  return fallbackItems;
}
