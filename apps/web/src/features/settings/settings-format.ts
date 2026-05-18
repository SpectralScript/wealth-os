import type { StatusTone } from "@/components/ui/status-pill";
import type { BrokerConnectionRead, BrokerSafetySwitchRead } from "@/types/broker";
import type { SystemComponentStatus } from "@/types/system";

export function formatDateTime(value: string | null | undefined) {
  if (!value) {
    return "尚无记录";
  }
  return new Intl.DateTimeFormat("zh-CN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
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
    live: "实盘",
    paper: "模拟",
    production: "生产",
    sandbox: "沙箱",
    test: "测试",
  };
  return labels[environment] ?? environment;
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
