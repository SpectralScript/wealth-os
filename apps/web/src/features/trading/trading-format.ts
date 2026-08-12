import type { StatusTone } from "@/components/ui/status-pill";
import { formatChinaDateTime } from "@/lib/time";
import type { BrokerStatusRead } from "@/types/broker";
import type { OrderSide } from "@/types/order";
import type { TargetPositionRead } from "@/types/rebalance";

export function formatDateTime(value: string | null | undefined) {
  return formatChinaDateTime(value);
}

export function formatPercent(value: string | number | null | undefined) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return "-";
  }
  return `${(parsed * 100).toFixed(2)}%`;
}

export function formatMoney(value: string | number | null | undefined) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return "-";
  }
  return parsed.toLocaleString("zh-CN", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  });
}

export function formatQuantity(value: string | number | null | undefined) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return "-";
  }
  return parsed.toLocaleString("zh-CN", {
    maximumFractionDigits: 4,
  });
}

export function hasIndustryEvidence(position: TargetPositionRead) {
  return (
    Boolean(position.industry_classification_record_id) ||
    Object.keys(position.industry_exposures).length > 0
  );
}

export function formatIndustryExposure(position: TargetPositionRead) {
  const exposures = Object.entries(position.industry_exposures)
    .map(([industry, exposure]) => [industry, Number(exposure)] as const)
    .filter(([, exposure]) => Number.isFinite(exposure) && exposure > 0)
    .sort((left, right) => right[1] - left[1]);
  if (exposures.length === 0) {
    return position.industry ?? "未分类";
  }
  const method = String(position.industry_lookthrough.method ?? "");
  if (
    method === "actual_portfolio_holdings" ||
    method === "periodic_portfolio_holdings"
  ) {
    const holdingDate = String(position.industry_lookthrough.holding_date ?? "未知日期");
    const top = exposures
      .slice(0, 2)
      .map(([industry, exposure]) => `${industry} ${(exposure * 100).toFixed(1)}%`)
      .join("、");
    const prefix =
      method === "actual_portfolio_holdings" ? "实际持仓穿透" : "定期报告穿透";
    return `${prefix} ${holdingDate} · ${exposures.length} 个行业 · ${top}`;
  }
  if (method !== "tracking_index_proxy") {
    return exposures[0]?.[0] ?? position.industry ?? "未分类";
  }
  const indexCode = String(position.industry_lookthrough.index_code ?? "跟踪指数");
  const top = exposures
    .slice(0, 2)
    .map(([industry, exposure]) => `${industry} ${(exposure * 100).toFixed(1)}%`)
    .join("、");
  return `指数穿透 ${indexCode} · ${exposures.length} 个行业 · ${top}`;
}

export function activeBrokerSafetySwitch(status: BrokerStatusRead) {
  return status.safety_switches.find((safetySwitch) => safetySwitch.is_active);
}

export function sideText(side: OrderSide | string) {
  return side === "buy" ? "买入" : side === "sell" ? "卖出" : side;
}

export function orderTypeText(orderType: string) {
  const labels: Record<string, string> = {
    limit: "限价",
    market: "市价",
  };
  return labels[orderType] ?? orderType;
}

export function timelineItemTypeText(itemType: string) {
  const labels: Record<string, string> = {
    order: "订单事件",
    order_execution: "订单执行",
    order_plan: "历史计划记录",
    risk_check: "风控检查",
    trade: "成交事件",
  };
  return labels[itemType] ?? itemType;
}

export function timelineStatusText(status: string) {
  const labels: Record<string, string> = {
    canceled: "已撤销",
    cancel_pending: "撤单确认中",
    completed: "已完成",
    failed: "失败",
    pending: "待处理",
    rejected: "已拒绝",
    submitted: "已提交",
  };
  return labels[status] ?? status;
}

export function planStatusText(status: string) {
  const labels: Record<string, string> = {
    approved: "已确认",
    canceled: "已撤销",
    cancel_pending: "撤单确认中",
    draft: "待预检查",
    filled: "已成交",
    partially_filled: "部分成交",
    rejected: "已拒绝",
    risk_checked: "已预检查",
    submitted: "已提交",
  };
  return labels[status] ?? status;
}

export function orderStatusText(status: string) {
  const labels: Record<string, string> = {
    canceled: "已撤销",
    cancel_pending: "撤单确认中",
    filled: "已成交",
    partially_filled: "部分成交",
    pending_submit: "待提交",
    rejected: "已拒绝",
    submitted: "已提交",
  };
  return labels[status] ?? status;
}

export function riskStatusText(status: string) {
  const labels: Record<string, string> = {
    BLOCK: "阻断",
    PASS: "通过",
    PENDING: "待预检查",
    WARN: "警告",
  };
  return labels[status] ?? status;
}

export function riskTone(status: string): StatusTone {
  if (status === "PASS") {
    return "ok";
  }
  if (status === "WARN" || status === "PENDING") {
    return "degraded";
  }
  if (status === "BLOCK") {
    return "failed";
  }
  return "neutral";
}

export function orderTone(status: string): StatusTone {
  if (status === "filled") {
    return "ok";
  }
  if (
    status === "submitted" ||
    status === "partially_filled" ||
    status === "cancel_pending"
  ) {
    return "degraded";
  }
  if (status === "rejected" || status === "canceled") {
    return "failed";
  }
  return "neutral";
}

export function severityTone(severity: string): StatusTone {
  if (severity === "critical") {
    return "failed";
  }
  if (severity === "warning") {
    return "degraded";
  }
  return "neutral";
}

export function severityText(severity: string) {
  const labels: Record<string, string> = {
    critical: "严重",
    high: "高",
    info: "提示",
    low: "低",
    medium: "中",
    warning: "警告",
  };
  return labels[severity] ?? labels[severity.toLowerCase()] ?? severity;
}

export function checkTypeText(checkType: string) {
  const labels: Record<string, string> = {
    cash_check: "现金可用性检查",
    concentration_check: "集中度检查",
    exposure_check: "仓位暴露",
  };
  return labels[checkType] ?? checkType;
}

export type TradingEvidenceItem = {
  label: string;
  value: string;
};

export function evidenceItems(evidence: Record<string, unknown>): TradingEvidenceItem[] {
  const labels: Record<string, string> = {
    available_cash: "可用现金",
    current_exposure: "当前暴露",
    max_exposure: "最大暴露",
    order_value: "订单金额",
    position_value: "持仓市值",
    required_cash: "预计需要现金",
  };
  const moneyKeys = new Set([
    "available_cash",
    "order_value",
    "position_value",
    "required_cash",
  ]);
  return Object.entries(evidence)
    .filter(([, value]) => value !== null && value !== undefined)
    .map(([key, value]) => ({
      label: labels[key] ?? key,
      value: formatEvidenceValue(value, moneyKeys.has(key)),
    }));
}

export function evidenceText(evidence: Record<string, unknown>) {
  return evidenceItems(evidence).map((item) => `${item.label}：${item.value}`);
}

function formatEvidenceValue(value: unknown, isMoney: boolean): string {
  if (Array.isArray(value)) {
    return value.length > 0 ? value.map((item) => formatEvidenceValue(item, false)).join("、") : "无";
  }

  if (typeof value === "boolean") {
    return value ? "是" : "否";
  }

  if (isMoney) {
    return formatMoney(value as string | number | null | undefined);
  }

  return String(value);
}

export function environmentText(environment: string) {
  const labels: Record<string, string> = {
    live: "实盘",
    production: "生产",
    sandbox: "模拟",
    test: "测试",
  };
  return labels[environment] ?? environment;
}

export function issueTypeText(issueType: string) {
  const labels: Record<string, string> = {
    MISSING_DAILY_BAR: "缺少日 K",
    MISSING_TRADE_DATE: "缺少开市日行情",
    STALE_DATA: "数据滞后",
    available_cash_mismatch: "可用现金不一致",
    available_quantity_mismatch: "可卖数量不一致",
    broker_snapshot_missing: "券商账户快照缺失",
    broker_snapshot_pull_failed: "券商账户主动补拉失败",
    broker_snapshot_stale: "券商账户快照过期",
    cash_balance_mismatch: "现金余额不一致",
    execution_commission_mismatch: "成交佣金不一致",
    execution_currency_mismatch: "成交币种不一致",
    execution_order_mismatch: "成交关联订单不一致",
    execution_price_mismatch: "成交价格不一致",
    execution_quantity_mismatch: "成交数量不一致",
    execution_tax_mismatch: "成交税费不一致",
    missing_broker_execution: "券商账单成交缺失",
    missing_broker_order: "券商活动订单缺失",
    missing_broker_position: "券商持仓缺失",
    order_filled_quantity_mismatch: "订单累计成交不一致",
    order_remaining_quantity_mismatch: "订单剩余数量不一致",
    order_status_mismatch: "订单状态不一致",
    position_quantity_mismatch: "持仓数量不一致",
    unexpected_broker_order: "券商存在未知活动订单",
    unexpected_broker_position: "券商存在未知持仓",
    unexpected_broker_execution: "券商存在未知成交",
  };
  return labels[issueType] ?? labels[issueType.toUpperCase()] ?? issueType;
}

export function issueStatusText(status: string) {
  const labels: Record<string, string> = {
    OPEN: "待处理",
    RESOLVED: "已处理",
    open: "待处理",
    ignored: "已忽略",
    resolved: "已处理",
  };
  return labels[status] ?? status;
}

export function safetyScopeText(scopeType: string) {
  const labels: Record<string, string> = {
    account: "账户",
    adapter: "券商适配器",
    global: "全局",
    portfolio: "组合",
  };
  return labels[scopeType] ?? scopeType;
}

export function brokerTypeText(brokerType: string) {
  const labels: Record<string, string> = {
    "*": "全部券商",
    live: "实盘券商",
    paper: "模拟券商",
    simulated: "本地模拟",
  };
  return labels[brokerType] ?? brokerType;
}

export function accountTypeText(accountType: string) {
  const labels: Record<string, string> = {
    cash: "现金账户",
    margin: "信用账户",
    paper: "模拟账户",
    simulated: "本地模拟账户",
  };
  return labels[accountType] ?? accountType;
}

export function safetyEnvironmentText(environment: string) {
  const labels: Record<string, string> = {
    "*": "全部环境",
    live: "实盘",
    production: "生产",
    sandbox: "沙箱",
    test: "测试",
  };
  return labels[environment] ?? environment;
}

export function switchText(switchCode: string) {
  const labels: Record<string, string> = {
    emergency_stop: "紧急停止",
    reconciliation_block: "对账差异阻断",
    broker_event_block: "券商回报异常阻断",
  };
  return labels[switchCode] ?? switchCode;
}
