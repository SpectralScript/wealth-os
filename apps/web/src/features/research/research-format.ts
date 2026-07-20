import type { StatusTone } from "@/components/ui/status-pill";
import { currentChinaIsoMonth, formatChinaDateTime, todayChinaIsoDate } from "@/lib/time";
import type { BacktestRunRead } from "@/types/backtest";
import type { InstrumentDataFreshnessRead } from "@/types/market";

export function directionText(direction: string) {
  return direction === "buy" ? "买入" : direction === "sell" ? "卖出" : direction;
}

export function eventTypeText(eventType: string) {
  const labels: Record<string, string> = {
    announcement: "公告事件",
    earnings: "财报事件",
    news: "新闻事件",
    policy: "政策事件",
  };
  return labels[eventType] ?? eventType;
}

export function runStatusText(status: string) {
  const labels: Record<string, string> = {
    active: "生效中",
    completed: "已完成",
    dismissed: "已忽略",
    expired: "已过期",
    failed: "失败",
    running: "运行中",
  };
  return labels[status] ?? status;
}

export function runTypeText(runType: string) {
  const labels: Record<string, string> = {
    daily_signal: "每日信号生成",
    manual: "手动运行",
    scheduled: "定时运行",
  };
  return labels[runType] ?? runType;
}

export function listingStatusText(status: string) {
  const labels: Record<string, string> = {
    delisted: "已退市",
    listed: "上市",
    pending: "已过会/待上市",
    paused: "暂停上市",
    suspended: "停牌",
  };
  return labels[status] ?? labels[status.toLowerCase()] ?? status;
}

export function formatDateTime(value: string | null | undefined) {
  return value ? formatChinaDateTime(value) : "-";
}

export function formatPercent(value: string | number | undefined) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return "-";
  }
  return `${(parsed * 100).toFixed(2)}%`;
}

export function metricText(value: string | number | undefined) {
  return value === undefined ? "-" : String(value);
}

export function symbolsText(run: BacktestRunRead | null | undefined) {
  const symbols = run?.universe.symbols;
  return Array.isArray(symbols) ? symbols.join("、") : "-";
}

export function freshnessTone(status: string | undefined): StatusTone {
  if (status === "fresh") {
    return "ok";
  }
  if (status === "stale") {
    return "degraded";
  }
  if (status === "missing") {
    return "failed";
  }
  return "neutral";
}

export function freshnessText(dataFreshness: InstrumentDataFreshnessRead | null) {
  if (!dataFreshness) {
    return "尚未选择标的";
  }
  if (dataFreshness.status === "fresh") {
    return `数据正常：${dataFreshness.latest_trade_date ?? "-"}`;
  }
  if (dataFreshness.status === "stale") {
    return `数据滞后：${dataFreshness.latest_trade_date ?? "-"} / 预期 ${
      dataFreshness.expected_latest_trade_date ?? "-"
    }`;
  }
  if (dataFreshness.status === "missing") {
    return `数据缺失：预期 ${dataFreshness.expected_latest_trade_date ?? "-"}`;
  }
  return "数据状态未知";
}

export function currentIsoMonth() {
  return currentChinaIsoMonth();
}

export function todayIsoDate() {
  return todayChinaIsoDate();
}
