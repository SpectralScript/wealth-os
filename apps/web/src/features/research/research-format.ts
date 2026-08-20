import type { StatusTone } from "@/components/ui/status-pill";
import { currentChinaIsoMonth, formatChinaDateTime, todayChinaIsoDate } from "@/lib/time";
import type { InstrumentDataFreshnessRead } from "@/types/market";

export function eventTypeText(eventType: string) {
  const labels: Record<string, string> = {
    announcement: "公告事件",
    earnings: "财报事件",
    news: "新闻事件",
    policy: "政策事件",
  };
  return labels[eventType] ?? eventType;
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
