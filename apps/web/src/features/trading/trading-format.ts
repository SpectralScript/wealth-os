import type { StatusTone } from "@/components/ui/status-pill";
import { formatChinaDateTime } from "@/lib/time";
import type { OrderSide } from "@/types/order";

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

export function planStatusText(status: string) {
  const labels: Record<string, string> = {
    approved: "已确认",
    draft: "待预检查",
    filled: "已成交",
    rejected: "已拒绝",
    risk_checked: "已预检查",
    submitted: "已提交",
  };
  return labels[status] ?? status;
}

export function orderStatusText(status: string) {
  const labels: Record<string, string> = {
    canceled: "已撤销",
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
  if (status === "submitted" || status === "partially_filled") {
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

export function checkTypeText(checkType: string) {
  const labels: Record<string, string> = {
    cash_check: "现金可用性检查",
    concentration_check: "集中度检查",
    exposure_check: "仓位暴露",
  };
  return labels[checkType] ?? checkType;
}

export function evidenceText(evidence: Record<string, unknown>) {
  const labels: Record<string, string> = {
    available_cash: "可用现金",
    required_cash: "预计需要现金",
  };
  return Object.entries(evidence)
    .filter(([, value]) => value !== null && value !== undefined)
    .map(([key, value]) => `${labels[key] ?? key}：${String(value)}`);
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

export function switchText(switchCode: string) {
  const labels: Record<string, string> = {
    emergency_stop: "紧急停止",
  };
  return labels[switchCode] ?? switchCode;
}
