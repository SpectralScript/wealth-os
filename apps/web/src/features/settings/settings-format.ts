import type { StatusTone } from "@/components/ui/status-pill";
import { formatChinaDateTime } from "@/lib/time";
import type { BrokerConnectionRead, BrokerSafetySwitchRead } from "@/types/broker";
import type { SystemComponentStatus } from "@/types/system";

export function formatDateTime(value: string | null | undefined) {
  if (!value) {
    return "尚无记录";
  }
  return formatChinaDateTime(value);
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

export function isActiveSession(value: { expires_at: string; revoked_at: string | null }) {
  return value.revoked_at === null && new Date(value.expires_at).getTime() > Date.now();
}

export function systemTone(status: SystemComponentStatus["status"]): StatusTone {
  const tones: Record<SystemComponentStatus["status"], StatusTone> = {
    failed: "failed",
    ok: "ok",
    unknown: "neutral",
    warning: "degraded",
  };
  return tones[status];
}

export function connectionTone(status: BrokerConnectionRead["status"]): StatusTone {
  if (status === "connected") {
    return "ok";
  }
  if (status === "error") {
    return "failed";
  }
  return "neutral";
}

export function connectionStatusText(status: BrokerConnectionRead["status"]) {
  const labels: Record<string, string> = {
    connected: "已连接",
    disconnected: "未连接",
    error: "异常",
  };
  return labels[status] ?? status;
}

export function environmentText(environment: string) {
  const labels: Record<string, string> = {
    "*": "全部环境",
    live: "实盘",
    paper: "模拟",
    production: "生产",
    sandbox: "沙箱",
    test: "测试",
  };
  return labels[environment] ?? environment;
}

export function systemEnvironmentText(environment: string) {
  const labels: Record<string, string> = {
    development: "开发环境",
    local: "本地环境",
    production: "生产环境",
    staging: "预发环境",
    test: "测试环境",
  };
  return labels[environment] ?? environment;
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
  };
  return labels[accountType] ?? accountType;
}

export function scopeText(scopeType: BrokerSafetySwitchRead["scope_type"]) {
  const labels: Record<string, string> = {
    account: "账户",
    adapter: "适配器",
    global: "全局",
    portfolio: "组合",
  };
  return labels[scopeType] ?? scopeType;
}

export function switchText(switchCode: BrokerSafetySwitchRead["switch_code"]) {
  const labels: Record<string, string> = {
    emergency_stop: "紧急停止",
    live_trading_disabled: "暂停实盘",
  };
  return labels[switchCode] ?? switchCode;
}

export function formatCapabilities(capabilities: Record<string, unknown>) {
  const labels: Record<string, string> = {
    account_snapshot: "账户快照",
    cancel_order: "撤单",
    place_order: "下单",
    query_account: "账户查询",
    query_orders: "订单查询",
    query_positions: "持仓查询",
    submit_order: "提交订单",
  };
  const enabled = Object.entries(capabilities)
    .filter(([, value]) => value === true)
    .map(([key]) => labels[key] ?? key);
  return enabled.length > 0 ? enabled.join(" / ") : "未开启交易能力";
}
